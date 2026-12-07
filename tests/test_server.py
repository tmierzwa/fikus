"""Testy serwera przez klienta MCP w tym samym procesie: tak, jak widzi go aplikacja."""
import asyncio
import json

import pytest
from mcp import Client

from fikus.server import mcp


def _run(coro_fn):
    async def go():
        async with Client(mcp) as client:
            return await coro_fn(client)
    return asyncio.run(go())


def _call(name, args=None):
    return _run(lambda c: c.call_tool(name, args or {}))


def test_every_tool_is_read_only_and_has_output_schema():
    tools = _run(lambda c: c.list_tools()).tools
    assert {t.name for t in tools} == {"get_parameter", "get_history", "list_parameters", "list_profiles",
                                       "deadlines", "get_schema", "changes"}
    for t in tools:
        assert t.title and t.description
        assert t.annotations.read_only_hint and t.annotations.open_world_hint is False
        assert t.output_schema, t.name
        for name, prop in t.input_schema.get("properties", {}).items():
            assert prop.get("description"), f"{t.name}.{name} bez opisu"


def test_result_has_structured_content_and_matching_text():
    r = _call("get_parameter", {"id": "zdrowotna.minimum", "as_of": "2026-03-15"})
    assert not r.is_error
    assert r.structured_content["value"] == 432.54
    assert json.loads(r.content[0].text)["value"] == 432.54


@pytest.mark.parametrize("name,args,expected", [
    ("get_parameter", {"id": "nie.ma"}, "Nieznany parametr"),
    ("get_parameter", {"id": "zdrowotna.minimum", "as_of": "2026-13-01"}, "as_of"),
    ("list_parameters", {"profile": "nie_ma"}, "Nieznany profil"),
    ("deadlines", {"profile": "przyklad_ryczalt", "year": 2026, "month": 13}, "month"),
    ("changes", {"since": "wczoraj"}, "since"),
])
def test_bad_arguments_are_tool_errors(name, args, expected):
    r = _call(name, args)
    assert r.is_error
    assert expected in r.content[0].text


def test_missing_version_is_a_result_not_an_error():
    r = _call("get_parameter", {"id": "zdrowotna.ryczalt.skladka", "as_of": "2027-01-01"})
    assert not r.is_error and r.structured_content["found"] is False


def test_deadlines_through_protocol():
    r = _call("deadlines", {"profile": "przyklad_liniowy", "year": 2026, "month": 12})
    assert not r.is_error
    assert r.structured_content["non_working_days"] == ["2026-12-24", "2026-12-25", "2026-12-26"]


def test_get_schema_follows_settlement_period():
    r = _call("get_schema", {"form": "JPK_V7M", "as_of": "2026-01-01"})
    assert not r.is_error and r.structured_content["value"]["system_code"] == "JPK_V7M (2)"
    r = _call("get_schema", {"form": "JPK_V7M", "as_of": "2026-02-01"})
    assert r.structured_content["value"]["system_code"] == "JPK_V7M (3)"
    r = _call("get_schema", {"form": "VAT-7", "as_of": "2026-02-01"})
    assert not r.is_error and r.structured_content["value"]["system_code"] == "VAT-7 (23)"
    r = _call("get_schema", {"form": "VAT-7K", "as_of": "2026-01-01"})
    assert r.structured_content["value"]["system_code"] == "VAT-7K (16)"
    r = _call("get_schema", {"form": "VAT-UE", "as_of": "2026-02-01"})
    assert not r.is_error and r.structured_content["found"] is False


def test_get_schema_jpk_ewp():
    r = _call("get_schema", {"form": "JPK_EWP", "as_of": "2026-01-01"})
    assert not r.is_error and r.structured_content["found"] is True
    value = r.structured_content["value"]
    assert value["variant"] == 4 and value["system_code"] == "JPK_EWP (4)"
    tools = {t.name: t for t in _run(lambda c: c.list_tools()).tools}
    assert "JPK_EWP" in tools["get_schema"].description


def test_deadlines_list_revenue_record_entry_for_flat_rate_only():
    ids = {d["id"] for d in _call("deadlines", {"profile": "przyklad_ryczalt", "year": 2026, "month": 11})
           .structured_content["deadlines"]}
    assert "termin.ewidencja_przychodow_wpis" in ids
    assert "termin.zaliczka_ryczalt" not in ids        # profil płaci ryczałt kwartalnie
    ids = {d["id"] for d in _call("deadlines", {"profile": "przyklad_liniowy", "year": 2026, "month": 11})
           .structured_content["deadlines"]}
    assert "termin.ewidencja_przychodow_wpis" not in ids


def test_get_schema_zus_dra_by_filing_date():
    r = _call("get_schema", {"form": "ZUS_DRA", "as_of": "2026-05-01"})
    assert not r.is_error and r.structured_content["value"]["legal_act"] == "Dz.U. 2026 poz. 518"
    r = _call("get_schema", {"form": "ZUS_DRA", "as_of": "2026-04-30"})
    assert r.structured_content["found"] is False


def test_confidence_reports_medium_level_scope_and_unconfirmed_fields():
    edge = _call("get_parameter", {"id": "schemat.zus_dra", "as_of": "2026-06-01"})
    conf = edge.structured_content["confidence"]
    assert conf["level"] == "średnia" and conf["open_issue_scope"] == "edge_case"
    schema = _call("get_parameter", {"id": "schemat.pit_28", "as_of": "2026-11-26"})
    assert "system_code" in schema.structured_content["confidence"]["unconfirmed_fields"]
    levels = {c["confidence"] for c in _call("changes", {"since": "2026-01-01"}).structured_content["items"]}
    assert levels <= {"wysoka", "średnia", "niska"} and "średnia" in levels


def test_get_schema_accepts_hyphen_and_lowercase():
    for form in ("PIT-36L", "pit_36l", "PIT_36L", "pit-36l"):
        r = _call("get_schema", {"form": form, "as_of": "2026-01-01"})
        assert not r.is_error and r.structured_content["id"] == "schemat.pit_36l"
        assert r.structured_content["found"] is True
    r = _call("get_schema", {"form": "PIT-28", "as_of": "2025-01-01"})
    assert r.structured_content["found"] is True and r.structured_content["value"]["form"].startswith("PIT-28")


def test_get_schema_description_lists_every_schema_in_data():
    from fikus.server import _form_symbol, store
    tool = next(t for t in _run(lambda c: c.list_tools()).tools if t.name == "get_schema")
    pids = [p for p in store.params if p.startswith("schemat.")]
    assert "KEDU" in tool.description
    for pid in pids:
        form = _form_symbol(pid)
        assert form in tool.description
        assert _call("get_schema", {"form": form}).structured_content["id"] == pid


@pytest.mark.parametrize("forms,expected", [
    ([], "Danych schematów jeszcze nie ma"),
    (["PIT-28"], "Są dane dla PIT-28;"),
    (["JPK_V7K", "JPK_V7M", "PIT-28"], "Są dane dla JPK_V7K, JPK_V7M i PIT-28;"),
])
def test_form_list_in_get_schema_description(forms, expected):
    from fikus.server import _forms_sentence
    assert _forms_sentence(forms).startswith(expected)


# --- Poziomy szczegółowości, wyszukiwanie i strony (decyzje z 28 listopada 2026 r.) ----------

def _all_pages(name, args):
    items, cursor, totals = [], None, set()
    while True:
        r = _call(name, args | ({"cursor": cursor} if cursor else {}))
        assert not r.is_error, r.content[0].text
        sc = r.structured_content
        items += sc["items"]
        totals.add(sc["total"])
        cursor = sc["next_cursor"]
        if cursor is None:
            return items, totals


def test_query_finds_parameters_without_knowing_ids():
    r = _call("list_parameters", {"query": "składki zdrowotnej"}).structured_content
    ids = {i["id"] for i in r["items"]}
    assert {"zdrowotna.minimum", "zasada.liniowy_zdrowotna", "podatek.liniowy.limit_skladki_zdrowotnej"} <= ids
    assert r["total"] == len(ids) and r["next_cursor"] is None
    assert {i["id"] for i in _call("list_parameters", {"query": "SKLADKA ZDROWOTNA"})
            .structured_content["items"]} == ids
    empty = _call("list_parameters", {"query": "xyzzy qwerty"}).structured_content
    assert empty["total"] == 0 and "słów" in empty["hint"]
    assert {i["id"] for i in _call("list_parameters", {"query": "ulga dla dzieci"}).structured_content["items"]} \
        == {"ulga.dzieci.kwoty", "ulga.dzieci.limit_dochodow"}          # bez słów pomocniczych
    stawki = {i["id"] for i in _call("list_parameters", {"query": "stawki"}).structured_content["items"]}
    assert "ryczalt.stawki" in stawki and "zus.podstawa_minimalna" not in stawki    # od początku słowa


@pytest.mark.parametrize("query, first", [
    ("roczny limit podstawy składek emerytalnych rentowych trzydziestokrotność", "zus.limit_rocznej_podstawy"),
    ("PIT-28 termin zeznanie roczne", "termin.zeznanie_ryczalt"),
    ("dni wolne", "kalendarz.dni_wolne"),
    ("przesunięcie terminu", "zasada.przesuniecie_terminu"),
    ("ryczałt stawki", "ryczalt.stawki"),
])
def test_longer_queries_rank_the_best_match_first(query, first):
    # Agent dopisuje słowa, których nazwa nie ma: wystarczy, że pasuje większość z nich.
    assert _call("list_parameters", {"query": query}).structured_content["items"][0]["id"] == first


def test_filters_combine():
    r = _call("list_parameters", {"query": "zdrowotna", "kind": "rule"}).structured_content
    assert r["items"] and all(i["kind"] == "rule" for i in r["items"])
    r = _call("list_parameters", {"ids": ["zdrowotna.minimum", "vat.limit_zwolnienia"]}).structured_content
    assert [i["id"] for i in r["items"]] == ["vat.limit_zwolnienia", "zdrowotna.minimum"]
    r = _call("list_parameters", {"ids": ["zdrowotna.minimm"]})
    assert r.is_error and "zdrowotna.minimum" in r.content[0].text


def test_summary_is_the_default_and_matches_full_result():
    summary = _call("list_parameters", {"ids": ["zdrowotna.minimum", "zasada.liniowy_zdrowotna"],
                                        "as_of": "2026-11-15"}).structured_content
    assert summary["detail"] == "summary"
    by_id = {i["id"]: i for i in summary["items"]}
    full = _call("get_parameter", {"id": "zdrowotna.minimum", "as_of": "2026-11-15"}).structured_content
    s = by_id["zdrowotna.minimum"]
    assert s["value"] == full["value"] and s["valid_from"] == full["valid_from"]
    assert s["confidence"]["level"] == full["confidence"]["level"]
    assert "sources" not in s
    rule = by_id["zasada.liniowy_zdrowotna"]
    assert rule["value"] is None and rule["steps_count"] > 0 and rule["kind"] == "rule"
    assert rule["confidence"]["has_open_issue"] is True


def test_standard_level_has_steps_and_sources_without_quotes():
    r = _call("get_parameter", {"id": "zasada.liniowy_zdrowotna", "as_of": "2026-11-15", "detail": "standard"})
    sc = r.structured_content
    assert sc["value"]["steps"] and sc["confidence"]["open_issue"]
    assert sc["sources"] and all(s.get("quote") is None for s in sc["sources"])
    assert sc["verification"] is None


def test_index_level_shows_links_between_parameters():
    r = _call("list_parameters", {"ids": ["zdrowotna.minimum", "zasada.liniowy_zdrowotna"], "detail": "index",
                                  "as_of": "2026-11-15"}).structured_content
    by_id = {i["id"]: i for i in r["items"]}
    assert "zasada.liniowy_zdrowotna" in by_id["zdrowotna.minimum"]["used_by"]
    assert "zdrowotna.minimum" in by_id["zasada.liniowy_zdrowotna"]["related"]
    assert "value" not in by_id["zdrowotna.minimum"]
    # used_by: tylko zasady, które używają parametru w krokach (nie odsyłacze)
    from fikus.server import store
    from datetime import date
    for pid, users in store.related(date(2026, 11, 15))[1].items():
        for rule in users:
            steps = store.params[rule].at(date(2026, 11, 15)).value["steps"]
            assert any(pid in s.get("uses", []) for s in steps), (pid, rule)


@pytest.mark.parametrize("detail", ["index", "summary", "standard", "full"])
def test_pages_cover_every_parameter_once(detail):
    from fikus.server import store
    items, totals = _all_pages("list_parameters", {"detail": detail, "as_of": "2026-11-15"})
    assert [i["id"] for i in items] == sorted(store.params)
    assert totals == {len(store.params)}


def test_changes_summary_has_no_values_and_filters():
    sc = _call("changes", {"since": "2024-01-01"}).structured_content
    assert sc["detail"] == "summary" and sc["items"] and all("value" not in i for i in sc["items"])
    one = _call("changes", {"since": "2024-01-01", "ids": ["zdrowotna.minimum"], "detail": "full"}).structured_content
    assert {i["id"] for i in one["items"]} == {"zdrowotna.minimum"} and one["items"][0]["value"] is not None
    prof = _call("changes", {"since": "2024-01-01", "profile": "przyklad_ryczalt"}).structured_content
    assert "zdrowotna.ryczalt.skladka" in {i["id"] for i in prof["items"]}
    assert "zdrowotna.liniowy.stawka" not in {i["id"] for i in prof["items"]}


def test_empty_ids_mean_no_filter():
    assert _call("list_parameters", {"ids": []}).structured_content["total"] > 100


def test_bad_cursor_is_a_tool_error():
    r = _call("list_parameters", {"cursor": "abc"})
    assert r.is_error and "next_cursor" in r.content[0].text


def test_unknown_parameter_suggests_close_ids_and_search():
    r = _call("get_parameter", {"id": "zus.podstawa_minimalan"})
    text = r.content[0].text
    assert r.is_error and "zus.podstawa_minimalna" in text and "query" in text
    assert text.count(",") < 10          # nie cała lista identyfikatorów


def test_unknown_schema_lists_available_symbols():
    r = _call("get_schema", {"form": "VAT-UE"}).structured_content
    assert r["found"] is False and "JPK_V7M" in r["reason"] and "PIT-28" in r["reason"] and "VAT-7K" in r["reason"]


def test_instructions_say_when_to_use_the_server():
    from fikus.server import INSTRUCTIONS
    assert "zanim zaczniesz szukać w sieci" in INSTRUCTIONS
    assert "query" in INSTRUCTIONS


# Claude Code zapisuje do pliku wynik dłuższy niż 50 tys. znaków, zamiast pokazać go modelowi.
HARD_LIMIT = 50_000
DEFAULT_BUDGET = 40_500


def _text_len(name, args):
    r = _call(name, args)
    assert not r.is_error, r.content[0].text
    return len(r.content[0].text)


def test_default_answers_fit_the_budget():
    from fikus.server import store
    calls = [("list_parameters", {}), ("list_parameters", {"detail": "index"}),
             ("changes", {"since": "2024-01-01"})]
    calls += [("list_parameters", {"profile": p}) for p in store.profiles]
    calls += [("deadlines", {"profile": p, "year": 2026, "month": m}) for p in store.profiles for m in range(1, 13)]
    for name, args in calls:
        assert _text_len(name, args) <= DEFAULT_BUDGET, (name, args)


def test_every_answer_stays_under_the_hard_limit():
    from fikus.server import store
    for pid in store.params:
        args = {"id": pid, "as_of": "2026-11-15", "quotes": True}
        assert _text_len("get_parameter", args) <= HARD_LIMIT, pid
    for detail in ("standard", "full"):
        assert _text_len("list_parameters", {"detail": detail}) <= HARD_LIMIT
    assert _text_len("list_parameters", {"detail": "full", "quotes": True}) <= HARD_LIMIT
    assert _text_len("changes", {"since": "2024-01-01", "detail": "full"}) <= HARD_LIMIT


# --- Cytaty na żądanie (decyzja z 7 grudnia 2026 r.) -------------------------------------------

def test_default_answer_has_no_quotes_and_is_shorter_than_with_quotes():
    from fikus.server import store
    versions = [(p.id, v.valid_from.isoformat()) for p in store.params.values() for v in p.versions]
    for pid, day in versions:
        args = {"id": pid, "as_of": day}
        short, full = _call("get_parameter", args), _call("get_parameter", args | {"quotes": True})
        assert not short.is_error and not full.is_error, (pid, day)
        assert short.structured_content["found"], (pid, day)
        assert all("quote" not in s for s in short.structured_content["sources"]), (pid, day)
        # z quotes=true każde źródło ma pole quote, także puste przy źródle bez cytatu
        assert all("quote" in s for s in full.structured_content["sources"]), (pid, day)
        assert any(s["quote"] for s in full.structured_content["sources"]), (pid, day)
        assert len(short.content[0].text) < len(full.content[0].text), (pid, day)
        # poza cytatami odpowiedź jest ta sama: dowody (confirms), weryfikacja, pewność
        assert short.structured_content == full.structured_content | {
            "sources": [{k: v for k, v in s.items() if k != "quote"} for s in full.structured_content["sources"]]}, \
            (pid, day)


def test_quotes_come_on_request_in_every_tool_that_returns_full_sources():
    calls = [("list_parameters", {"ids": ["zdrowotna.minimum"], "detail": "full"}),
             ("get_history", {"id": "zdrowotna.minimum", "start": "2026-01-01", "detail": "full"}),
             ("get_schema", {"form": "PIT-36L", "as_of": "2026-01-01"})]
    for name, args in calls:
        short = json.loads(_call(name, args).content[0].text)
        full = json.loads(_call(name, args | {"quotes": True}).content[0].text)
        items = lambda r: r.get("items", [r])
        assert all("quote" not in s for i in items(short) for s in i["sources"]), name
        assert any(s.get("quote") for i in items(full) for s in i["sources"]), name


@pytest.mark.parametrize("name,args", [
    ("get_parameter", {"id": "zdrowotna.minimum", "detail": "standard"}),
    ("list_parameters", {"ids": ["zdrowotna.minimum"]}),
    ("get_history", {"id": "zdrowotna.minimum", "start": "2026-01-01", "detail": "standard"}),
])
def test_quotes_need_full_detail(name, args):
    r = _call(name, args | {"quotes": True})
    assert r.is_error and "detail=\"full\"" in r.content[0].text


def test_instructions_and_descriptions_say_how_to_get_quotes():
    from fikus.server import INSTRUCTIONS
    assert "quotes=true" in INSTRUCTIONS
    tools = {t.name: t for t in _run(lambda c: c.list_tools()).tools}
    for name in ("get_parameter", "list_parameters", "get_history", "get_schema"):
        assert "quotes" in tools[name].input_schema["properties"], name
    for name in ("get_parameter", "get_schema"):
        assert "quotes=true" in tools[name].description, name


# --- Profil podawany polami (decyzja z 28 listopada 2026 r.) ----------------------------------

def test_profile_fields_match_the_example_profile():
    from fikus.server import store
    for pid, prof in store.profiles.items():
        by_id = {i["id"] for i in _all_pages("list_parameters", {"profile": pid, "detail": "index"})[0]}
        by_fields = {i["id"] for i in _all_pages("list_parameters", prof.as_dict() | {"detail": "index"})[0]}
        assert by_id == by_fields, pid
        sc = _call("list_parameters", prof.as_dict() | {"detail": "index"}).structured_content
        assert sc["profile"] == prof.as_dict() and sc["profile_partial"] is False


def test_partial_profile_keeps_parameters_of_missing_fields():
    sc = _call("list_parameters", {"tax_form": "ryczalt", "detail": "index"}).structured_content
    ids = {i["id"] for i in _all_pages("list_parameters", {"tax_form": "ryczalt", "detail": "index"})[0]}
    assert sc["profile_partial"] is True
    assert {"termin.jpk_v7m", "termin.jpk_v7k_kwartal", "zdrowotna.ryczalt.skladka"} <= ids
    assert "zdrowotna.liniowy.stawka" not in ids


def test_every_combination_of_profile_fields_works():
    from itertools import product
    from fikus.model import profile_values
    names, values = zip(*profile_values().items())
    for combo in product(*values):
        args = dict(zip(names, combo))
        r = _call("deadlines", args | {"year": 2026, "month": 12})
        assert not r.is_error, (args, r.content[0].text)
        assert r.structured_content["profile_partial"] is False


def test_uncovered_field_value_is_flagged():
    sc = _call("list_parameters", {"vat": "zwolniony", "detail": "index"}).structured_content
    assert "vat=zwolniony" in sc["scope_warning"]
    assert _call("list_parameters", {"vat": "czynny_kwartalnie"}).structured_content["scope_warning"] is None


def test_profile_and_fields_together_are_an_error():
    r = _call("list_parameters", {"profile": "przyklad_ryczalt", "vat": "zwolniony"})
    assert r.is_error and "nie jedno i drugie" in r.content[0].text
    r = _call("deadlines", {"year": 2026, "month": 12, "zus": "maly"})
    assert r.is_error


def test_deadlines_without_profile_list_every_deadline_of_the_month():
    sc = _call("deadlines", {"year": 2026, "month": 12}).structured_content
    ids = {d["id"] for d in sc["deadlines"]}
    assert {"termin.zus", "termin.jpk_v7m", "termin.zaliczka_ryczalt", "termin.zaliczka_liniowy"} <= ids
    assert sc["profile"] is None and sc["profile_partial"] is False and sc["unresolved_fields"] == []
    assert all("applies_to" in d for d in sc["deadlines"])


def test_list_profiles_gives_fields_and_coverage():
    sc = _call("list_profiles").structured_content
    assert {p["id"] for p in sc["profiles"]} == {"przyklad_ryczalt", "przyklad_liniowy", "przyklad_skala"}
    fields = {f["name"]: {v["value"]: v["covered"] for v in f["values"]} for f in sc["fields"]}
    assert set(fields) == {"tax_form", "vat", "zus", "zaliczki"}
    assert fields["vat"]["zwolniony"] is False and fields["tax_form"]["ryczalt"] is True


def test_partial_deadlines_name_the_field_that_splits_them():
    # styczeń: termin zaliczki za grudzień i za IV kwartał przypadają w tym samym miesiącu
    args = {"year": 2027, "month": 1, "tax_form": "ryczalt", "vat": "czynny_kwartalnie"}
    sc = _call("deadlines", args).structured_content
    ids = {d["id"] for d in sc["deadlines"]}
    assert {"termin.zaliczka_ryczalt", "termin.ryczalt_kwartal"} <= ids
    assert "zaliczki" in sc["unresolved_fields"] and "vat" not in sc["unresolved_fields"]
    sc = _call("deadlines", args | {"zaliczki": "kwartalne"}).structured_content
    assert "termin.zaliczka_ryczalt" not in {d["id"] for d in sc["deadlines"]}
    assert "zaliczki" not in sc["unresolved_fields"]


def test_list_parameters_without_profile_has_no_profile_info():
    sc = _call("list_parameters", {"query": "limit VAT"}).structured_content
    assert sc["profile"] is None and sc["profile_partial"] is False and sc["unresolved_fields"] == []


def test_changes_take_profile_fields():
    all_ids = {i["id"] for i in _all_pages("changes", {"since": "2024-01-01"})[0]}
    ids = {i["id"] for i in _all_pages("changes", {"since": "2024-01-01", "tax_form": "liniowy"})[0]}
    assert ids < all_ids and "zdrowotna.ryczalt.skladka" not in ids
    r = _call("changes", {"since": "2024-01-01", "profile": "przyklad_ryczalt", "zus": "pelny"})
    assert r.is_error and "nie jedno i drugie" in r.content[0].text
    r = _call("deadlines", {"year": 2026, "month": 12, "profile": "przyklad_ryczalt", "zus": "pelny"})
    assert r.is_error and "nie jedno i drugie" in r.content[0].text


def test_store_resolve_profile_rejects_unknown_fields_and_values():
    from fikus.server import store
    with pytest.raises(ValueError):
        store.resolve_profile(None, {"tax_form": "ryczałt"})
    with pytest.raises(ValueError):
        store.resolve_profile(None, {"forma": "ryczalt"})
    assert store.deadlines_for({}, 2026, 12)["deadlines"] == store.deadlines_for(None, 2026, 12)["deadlines"]


# --- Historia parametru i terminy roku --------------------------------------------------------

def test_history_returns_versions_overlapping_the_period():
    from datetime import date
    from fikus.server import store
    pid = "zus.podstawa_minimalna"
    sc = _call("get_history", {"id": pid, "start": "2026-01-01", "end": "2027-12-31"}).structured_content
    expected = [v.valid_from.isoformat() for v in store.params[pid].versions
                if v.valid_from <= date(2027, 12, 31) and (v.valid_to is None or v.valid_to >= date(2026, 1, 1))]
    assert [i["valid_from"] for i in sc["items"]] == expected and sc["total"] == len(expected) >= 2
    one = _call("get_history", {"id": pid, "start": "2026-06-01", "end": "2026-06-30"}).structured_content
    assert one["total"] == 1 and one["items"][0]["valid_from"] == "2026-01-01"
    assert all("verification" not in i for i in sc["items"])
    full = _call("get_history", {"id": pid, "start": "2026-01-01", "detail": "full"}).structured_content
    assert all("quote" not in s for i in full["items"] for s in i["sources"])
    quoted = _call("get_history", {"id": pid, "start": "2026-01-01", "detail": "full", "quotes": True})
    assert quoted.structured_content["items"][0]["sources"][0]["quote"]


def test_history_errors():
    assert _call("get_history", {"id": "zus.podstawa_minimalnaa", "start": "2026-01-01"}).is_error
    r = _call("get_history", {"id": "zus.podstawa_minimalna", "start": "2026-02-01", "end": "2026-01-01"})
    assert r.is_error and "wcześniejszy" in r.content[0].text


def test_year_deadlines_equal_the_twelve_months():
    args = {"tax_form": "ryczalt", "vat": "czynny_miesiecznie"}
    year = _call("deadlines", args | {"year": 2026}).structured_content
    months = [_call("deadlines", args | {"year": 2026, "month": m}).structured_content for m in range(1, 13)]
    flat = {(mo, d["id"], d["valid_from"]) for d in year["deadlines"] for mo in d["months"]}
    assert flat == {(m["month"], d["id"], d["valid_from"]) for m in months for d in m["deadlines"]}
    assert all(m["deadlines"] and all(d["months"] == [m["month"]] for d in m["deadlines"]) for m in months)
    assert len(year["deadlines"]) == len({(d["id"], d["valid_from"]) for d in year["deadlines"]})
    assert year["non_working_days"] == [h for m in months for h in m["non_working_days"]]
    assert year["month"] is None and year["calendar_found"] is True
    assert all("quote" not in s for d in year["deadlines"] for s in d["sources"])
    # zasada przesunięcia zmienia się 1 października 2026 r.
    assert [c["valid_from"] for c in year["shift_rule_changes"]] == ["2026-10-01"]
    assert _call("deadlines", args | {"year": 2027}).structured_content["shift_rule_changes"] == []


def test_year_deadlines_fit_the_default_budget():
    for prof in (None, "przyklad_ryczalt"):
        for year in (2026, 2027):
            args = {"year": year} | ({"profile": prof} if prof else {})
            assert _text_len("deadlines", args) <= DEFAULT_BUDGET, (prof, year)


def test_deadlines_shift_rule_is_standard_and_mid_month_change_is_listed():
    sc = _call("deadlines", {"year": 2026, "month": 1}).structured_content
    assert sc["shift_rule"].get("verification") is None and all("quote" not in s for s in sc["shift_rule"]["sources"])
    assert sc["shift_rule_changes"] == []
    oct_ = _call("deadlines", {"year": 2026, "month": 10}).structured_content
    assert oct_["shift_rule"]["valid_from"] == "2026-10-01" and oct_["shift_rule_changes"] == []
    full = _call("get_parameter", {"id": "zasada.przesuniecie_terminu", "as_of": "2026-01-15",
                                   "quotes": True}).structured_content
    assert full["sources"][0]["quote"]


def test_year_without_calendar_says_so():
    sc = _call("deadlines", {"year": 2025}).structured_content
    assert sc["calendar_found"] is False and sc["non_working_days"] == []


def test_history_edge_cases():
    pid = "zus.podstawa_minimalna"
    empty = _call("get_history", {"id": pid, "start": "2024-01-01", "end": "2024-12-31"}).structured_content
    assert empty["total"] == 0 and empty["items"] == [] and "Nie zgaduj" in empty["reason"]
    open_end = _call("get_history", {"id": "zasada.przesuniecie_terminu", "start": "2020-01-01"}).structured_content
    assert open_end["reason"] is None and open_end["items"][-1]["valid_to"] is None
    assert [i["valid_from"] for i in open_end["items"]] == sorted(i["valid_from"] for i in open_end["items"])
    rule = open_end["items"][0]
    assert rule["value"] is None and rule["steps_count"] >= 1
    std = _call("get_history", {"id": pid, "start": "2026-01-01", "detail": "standard"}).structured_content
    assert all("quote" not in s for i in std["items"] for s in i["sources"])
    assert _call("get_history", {"id": pid, "start": "2026-01-01", "cursor": "x"}).is_error


# --- Poprawki przed 0.6.1 ----------------------------------------------------------------------

@pytest.mark.parametrize("form", ["PIT-36L", "pit_36l", "PIT36L", "PIT 36L", "schemat.pit_36l"])
def test_get_schema_accepts_common_spellings(form):
    sc = _call("get_schema", {"form": form}).structured_content
    assert sc["found"] and sc["id"] == "schemat.pit_36l"
    assert _call("get_schema", {"form": "JPK V7M"}).structured_content["id"] == "schemat.jpk_v7m"


@pytest.mark.parametrize("query, first", [("kiedy zapłacić ZUS", "termin.zus"),
                                          ("kwota wolna od podatku", "podatek.skala"),
                                          ("PIT36L", "schemat.pit_36l"),
                                          ("oznaczenie GTU_12", "zasada.jpk_v7_gtu")])
def test_search_ranks_the_expected_parameter_first(query, first):
    sc = _call("list_parameters", {"query": query, "detail": "index"}).structured_content
    assert sc["items"][0]["id"] == first


def test_empty_cursor_means_first_page_and_odd_digits_are_rejected():
    first = _call("list_parameters", {"detail": "index"}).structured_content
    assert _call("list_parameters", {"detail": "index", "cursor": ""}).structured_content == first
    r = _call("list_parameters", {"detail": "index", "cursor": "²"})
    assert r.is_error and "kursor" in r.content[0].text


def test_ryczalt_2027_rates_change_at_revenue_date_boundary():
    for as_of, start, end, related_rate in (
        ("2026-12-31", "2024-01-01", "2026-12-31", None),
        ("2027-01-01", "2027-01-01", None, 15),
    ):
        result = _call("get_parameter", {"id": "ryczalt.stawki", "as_of": as_of})
        assert not result.is_error
        data = result.structured_content
        assert data["valid_from"] == start and data.get("valid_to") == end
        assert data["value"]["pkt_1"] == 17
        rates = data["value"]["pkt_4"]
        assert rates["do_100000"] == 8.5 and rates["powyzej_100000"] == 12.5
        assert rates.get("powyzej_100000_od_podmiotu_powiazanego") == related_rate
        if related_rate is not None:
            assert "podmiotem powiązanym" in data["note"] and "wolne zawody" in data["note"]


def test_ryczalt_2027_unseparated_revenue_rate_keeps_p6_open():
    old = _call("get_parameter", {"id": "zasada.ryczalt_podstawa", "as_of": "2026-12-31"})
    new = _call("get_parameter", {"id": "zasada.ryczalt_podstawa", "as_of": "2027-01-01"})
    assert not old.is_error and not new.is_error
    assert old.structured_content["valid_to"] == "2026-12-31"
    data = new.structured_content
    assert data["valid_from"] == "2027-01-01"
    assert "dla pkt 4 stawkę 15%" in data["value"]["steps"][-1]["text"]
    assert "niewyjaśnione" in data["value"]["steps"][-1]["text"]
    assert data["confidence"]["open_issue_scope"] == "edge_case"
    assert "P6" in data["verification"]["open_issue"]
