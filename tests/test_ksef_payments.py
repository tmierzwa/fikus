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
