"""Granica stosowania oznaczeń płatności za faktury na poziomie MCP."""
import asyncio

from mcp import Client

from fikus.server import mcp


PARAM = "zasada.ksef_identyfikator_platnosci"


def _get(parameter, date):
    async def run():
        async with Client(mcp) as client:
            response = await client.call_tool("get_parameter", {"id": parameter, "as_of": date})
            assert not response.is_error
            return response.structured_content
    return asyncio.run(run())


def test_ksef_payment_date_not_invoice_date_selects_the_rule():
    assert not _get(PARAM, "2026-12-31")["found"]
    result = _get(PARAM, "2027-01-01")
    assert result["found"] and result["valid_from"] == "2027-01-01"
    assert "nie datę wystawienia faktury" in result["value"]["steps"][0]["text"]
    assert "pochodzi z 2026 r." in result["value"]["steps"][0]["text"]
    assert PARAM in _get("zasada.ksef_obowiazek", "2027-01-01")["see_also"]


def test_ksef_payment_rule_separates_mpp_and_ordinary_transfer():
    result = _get(PARAM, "2027-01-01")
    steps = result["value"]["steps"]
    assert all(term in steps[1]["text"] for term in ("podatnikami VAT czynnymi", "według dnia płatności"))
    assert "poleceniu zapłaty" in steps[2]["text"]
    assert "komunikatem o awarii" in steps[3]["text"]
    assert "art. 108a ust. 3 pkt 3" in steps[4]["basis"]
    assert "identyfikator zbiorczy KSeF" in steps[5]["text"]
    assert "wszystkie faktury" in steps[5]["text"]
    assert "wpisz słowo „zaliczka”" in steps[6]["text"]


def test_ksef_penalties_are_deferred_without_extending_invoice_exceptions():
    invoices = "zasada.ksef_obowiazek"

    before = _get(invoices, "2026-12-30")
    amended = _get(invoices, "2026-12-31")
    assert before["valid_to"] == "2026-12-30"
    assert amended["valid_from"] == amended["valid_to"] == "2026-12-31"
    assert "od 1 stycznia 2028 r." in amended["value"]["steps"][-1]["text"]
    assert any("art. 145m" in step["basis"] for step in amended["value"]["steps"])

    for day in ("2027-01-01", "2027-12-31"):
        result = _get(invoices, day)
        assert result["valid_from"] == "2027-01-01"
        assert result["valid_to"] == "2027-12-31"
        steps = result["value"]["steps"]
        assert "już nie obowiązują" in steps[1]["text"]
        assert "nie stosuje się jeszcze kar" in steps[-1]["text"]
        assert all("18,7%" not in step["text"] for step in steps)
        assert PARAM in result["see_also"]

    result = _get(invoices, "2028-01-01")
    assert result["valid_from"] == "2028-01-01"
    penalty = result["value"]["steps"][-1]
    assert "art. 106ni ust. 1 pkt 1" in penalty["basis"]
    assert "100%" in penalty["text"] and "18,7%" in penalty["text"]
    assert _get(PARAM, "2028-01-01")["valid_from"] == "2027-01-01"
