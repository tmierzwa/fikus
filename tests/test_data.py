import re
from datetime import date

import pytest

from fikus.cytaty import cached_text, quote_in
from fikus.model import Parameter, Version
from fikus.store import Store

store = Store()


def test_all_data_loads():
    assert store.params and store.profiles


def test_query_as_of():
    r = store.get("zdrowotna.minimum", date(2026, 3, 15))
    assert r["found"] and r["value"] == 432.54
    assert "cytat" in r["confidence"]["evidence"]
    jan = store.get("zdrowotna.minimum", date(2026, 1, 15))   # ostatni miesiąc roku składkowego 2025/2026
    assert jan["found"] and jan["value"] == 314.96


def test_profile_filter():
    ids = {r["id"] for r in store.for_profile("przyklad_ryczalt", date(2026, 6, 1))}
    assert {"zdrowotna.ryczalt.skladka", "zasada.ryczalt_podstawa"} <= ids
    assert "zdrowotna.minimum" not in ids


def test_deadlines_are_rules_not_dates():
    r = store.deadlines("przyklad_liniowy", 2026, 12)
    days = {d["id"]: d["day_of_month"] for d in r["deadlines"]}
    assert days == {"termin.zus": 20, "termin.jpk_v7m": 25, "termin.zaliczka_liniowy": 20}
    assert r["non_working_days"] == ["2026-12-24", "2026-12-25", "2026-12-26"]
    assert r["shift_rule"]["found"]
    assert "due" not in str(r)  # serwer nie podaje wyliczonych dat


def test_annual_deadline_only_in_its_month():
    may = {d["id"] for d in store.deadlines("przyklad_ryczalt", 2026, 5)["deadlines"]}
    june = {d["id"] for d in store.deadlines("przyklad_ryczalt", 2026, 6)["deadlines"]}
    assert "termin.roczne_rozliczenie_zdrowotnej" in may and "termin.roczne_rozliczenie_zdrowotnej" not in june


def test_overlap_rejected():
    v = {"value": 1, "sources": [{"title": "x", "url": "https://example.org"}],
         "verification": {"checked_at": "2026-01-01"}}
    with pytest.raises(ValueError):
        Parameter.model_validate({"id": "t", "name": "t", "versions": [
            {**v, "valid_from": "2026-01-01", "valid_to": "2026-12-31"},
            {**v, "valid_from": "2026-06-01"}]})


def test_zus_spoleczne_2026_for_full_zus():
    d = date(2026, 6, 1)
    ids = {r["id"] for r in store.for_profile("przyklad_ryczalt", d)}
    assert {"zus.podstawa_minimalna", "zus.stawka.emerytalna", "zus.stawka.rentowa",
            "zus.stawka.chorobowa", "zus.stawka.wypadkowa_do_9",
            "zus.stawka.fundusz_pracy", "zus.stawka.fundusz_solidarnosciowy"} <= ids
    assert "zus.podstawa_minimalna" not in {r["id"] for r in store.for_profile("przyklad_liniowy", d)}
    assert store.get("zus.podstawa_minimalna", d)["value"] == 5652.00
    assert store.get("zus.stawka.wypadkowa_do_9", date(2026, 3, 31))["value"] == 1.67


def test_quarterly_vat_deadlines():
    ids = lambda m: {d["id"] for d in store.deadlines("przyklad_ryczalt", 2026, m)["deadlines"]}
    assert "termin.jpk_v7k_kwartal" in ids(10) and "termin.jpk_v7k_ewidencja" not in ids(10)
    assert "termin.jpk_v7k_ewidencja" in ids(11) and "termin.jpk_v7k_kwartal" not in ids(11)
    assert "termin.jpk_v7m" not in ids(11)
    assert not {"termin.jpk_v7k_kwartal", "termin.jpk_v7k_ewidencja"} & {
        d["id"] for d in store.deadlines("przyklad_liniowy", 2026, 10)["deadlines"]}



def test_advance_deadline_follows_profile_payment_frequency():
    """Profil mówi, czy zaliczki są miesięczne, czy kwartalne; serwer zwraca tylko właściwy termin."""
    ids = lambda p, m: {d["id"] for d in store.deadlines(p, 2026, m)["deadlines"]}
    assert "termin.ryczalt_kwartal" in ids("przyklad_ryczalt", 10)
    assert "termin.zaliczka_ryczalt" not in ids("przyklad_ryczalt", 10)
    assert "termin.zaliczka_skala" in ids("przyklad_skala", 4)
    assert "termin.zaliczka_kwartalna_pit" not in ids("przyklad_skala", 4)

def test_ryczalt_health_follows_calendar_year():
    jan = store.get("zdrowotna.ryczalt.skladka", date(2026, 1, 1))
    assert jan["value"]["powyzej_300000"] == 1495.04
    assert store.get("zdrowotna.ryczalt.skladka", date(2025, 12, 31))["value"]["powyzej_300000"] == 1384.97
    assert not store.get("zdrowotna.ryczalt.skladka", date(2027, 1, 1))["found"]
    progi = store.get("zdrowotna.ryczalt.progi", date(2026, 1, 1))["value"]
    assert set(progi) == set(jan["value"]) - {"powyzej_300000"}
    ids = {r["id"] for r in store.for_profile("przyklad_ryczalt", date(2026, 1, 15))}
    assert {"zdrowotna.ryczalt.progi", "zasada.ryczalt_zdrowotna_prog_poprzedni_rok"} <= ids


def _version(**ver):
    return Version.model_validate({
        "valid_from": "2026-01-01", "value": 1,
        "sources": [{"title": "akt", "url": "https://example.org/1", "quote": "wynosi 1 %"},
                    {"title": "komunikat", "url": "https://example.org/2", "quote": "1 %", "kind": "control"}],
        "verification": {"checked_at": "2026-01-01", **ver}})


def test_confidence_needs_quote_and_two_more_kinds_of_evidence():
    assert _version().confidence()["level"] == "niska"                     # cytat + drugie źródło
    assert _version(agent_check="2026-01-02").confidence()["level"] == "wysoka"
    assert _version(agent_check="2026-01-02", open_issue="sprzeczne źródła").confidence()["level"] == "niska"


def test_open_question_about_an_edge_case_gives_medium_confidence():
    edge = _version(agent_check="2026-01-02", open_issue="przypadek brzegowy", open_issue_scope="edge_case")
    assert edge.confidence()["level"] == "średnia"
    assert edge.confidence()["open_issue_scope"] == "edge_case"
    # Bez zakresu pytanie dotyczy wartości, a przy niepełnych dowodach zakres nie podnosi pewności.
    assert _version(agent_check="2026-01-02", open_issue="?").confidence()["open_issue_scope"] == "value"
    assert _version(open_issue="?", open_issue_scope="edge_case").confidence()["level"] == "niska"
    with pytest.raises(ValueError):
        _version(open_issue_scope="edge_case")


def _composite(*sources):
    return Version.model_validate({
        "valid_from": "2026-01-01", "value": {"variant": 3, "code": "X (3)"},
        "sources": list(sources), "verification": {"checked_at": "2026-01-01", "agent_check": "2026-01-02"}})


def test_composite_value_can_be_confirmed_field_by_field():
    a = {"title": "broszura", "url": "https://example.org/a", "quote": "q", "confirms": ["variant", "code", "period"]}
    b = {"title": "strona", "url": "https://example.org/b", "quote": "q", "confirms": ["variant", "period"]}
    c = {"title": "rejestr", "url": "https://example.org/c", "quote": "q", "confirms": ["code"]}
    assert _composite(a, b, c).confidence()["level"] == "wysoka"
    assert _composite(a, b).confidence()["level"] == "niska"          # kod podaje tylko jeden dokument
    assert _composite(a, b).confidence()["unconfirmed_fields"] == ["code"]
    assert "unconfirmed_fields" not in _version().confidence()
    same_doc = {**c, "url": a["url"]}
    assert _composite(a, b, same_doc).confidence()["level"] == "niska"  # jeden dokument liczy się raz
    with pytest.raises(ValueError):
        _composite(a, {**b, "confirms": ["wersja"]})                    # nieznane pole
    with pytest.raises(ValueError):
        _composite(a, {**b, "confirms": []})                            # pusta lista
    with pytest.raises(ValueError):
        _composite(a, {k: v for k, v in b.items() if k != "quote"})     # confirms bez cytatu
    # Źródło kontrolne bez confirms nie zastępuje potwierdzania pól, gdy wersja go używa.
    control = {"title": "portal", "url": "https://example.org/d", "kind": "control"}
    assert _composite(a, b, control).confidence()["level"] == "niska"
    with pytest.raises(ValueError):
        Version.model_validate({"valid_from": "2026-01-01", "value": {"period": 1}, "sources": [a],
                                "verification": {"checked_at": "2026-01-01"}})



def test_composite_value_without_confirms_has_no_second_source():
    """Drugie źródło z jednym cytatem nie potwierdza całej tabeli: każde pole potwierdza się osobno."""
    primary = {"title": "akt", "url": "https://example.org/akt", "quote": "q"}
    control = {"title": "MF", "url": "https://example.org/mf", "quote": "q", "kind": "control"}
    conf = _composite(primary, control).confidence()
    assert conf["level"] == "niska"
    assert conf["unconfirmed_fields"] == ["variant", "code", "period"]
    # Wartość z jednym polem i zasada bez confirms potwierdzają się jak dotąd.
    single = Version.model_validate({
        "valid_from": "2026-01-01", "value": {"variant": 3}, "sources": [primary, control],
        "verification": {"checked_at": "2026-01-01", "agent_check": "2026-01-02"}})
    assert single.confidence()["level"] == "wysoka"
    deadline = Version.model_validate({
        "valid_from": "2026-01-01", "value": {"day_of_month": 30, "month": 4}, "sources": [primary, control],
        "verification": {"checked_at": "2026-01-01", "agent_check": "2026-01-02"}})
    assert deadline.confidence()["level"] == "wysoka"

def test_quote_matching_ignores_layout_but_not_content():
    text = "Składka wynosi\n9 % podstawy wy-\nmiaru – na „ubezpieczenie”"
    assert quote_in('składka wynosi 9 % podstawy wymiaru - na "ubezpieczenie"', text)
    assert not quote_in("Składka wynosi 8 % podstawy", text)
    assert quote_in("Schemat_JPK_PKPIR(3)_v1-0", "Schemat\u200b_JPK\u200b_PKPIR(3)\u200b_v1-0")


def test_quotes_match_cached_official_texts():
    checked = 0
    for p in store.params.values():
        for v in p.versions:
            for s in v.sources:
                text = s.quote and cached_text(s.url)
                if text:
                    assert quote_in(s.quote, text), f"{p.id} {v.valid_from}: cytatu nie ma w {s.url}"
                    checked += 1
    if not checked:
        pytest.skip("brak tekstów źródeł w .cache/zrodla (uruchom scripts/sprawdz_cytaty.py)")


def test_unknown_profile_and_bad_month_raise():
    with pytest.raises(ValueError, match="nieznany profil"):
        store.for_profile("nie_ma", date(2026, 6, 1))
    with pytest.raises(ValueError, match="nieznany profil"):
        store.deadlines("nie_ma", 2026, 6)
    with pytest.raises(ValueError):
        store.deadlines("przyklad_ryczalt", 2026, 13)


def test_source_url_must_be_https():
    with pytest.raises(ValueError):
        _version().model_validate({"valid_from": "2026-01-01", "value": 1,
                                   "sources": [{"title": "x", "url": "file:///etc/passwd"}],
                                   "verification": {"checked_at": "2026-01-01"}})


def test_deadline_version_starting_mid_month_is_listed():
    src = [{"title": "akt", "url": "https://example.org/a"}]
    ver = {"checked_at": "2026-01-01"}
    p = Parameter.model_validate({"id": "termin.test", "name": "t", "kind": "deadline", "versions": [
        {"valid_from": "2026-01-01", "valid_to": "2026-03-14", "value": {"day_of_month": 20},
         "sources": src, "verification": ver},
        {"valid_from": "2026-03-15", "value": {"day_of_month": 25}, "sources": src, "verification": ver}]})
    s = Store()
    s.params[p.id] = p
    days = [d["day_of_month"] for d in s.deadlines("przyklad_ryczalt", 2026, 3)["deadlines"]
            if d["id"] == "termin.test"]
    assert days == [20, 25]


def test_source_fetch_refuses_redirect_outside_https():
    import urllib.error
    import urllib.request

    from fikus.cytaty import _HttpsOnlyRedirects
    req = urllib.request.Request("https://example.org/a")
    with pytest.raises(urllib.error.URLError):
        _HttpsOnlyRedirects().redirect_request(req, None, 302, "Found", {}, "http://example.org/b")


def test_deadline_without_day_is_rejected_at_load():
    with pytest.raises(ValueError, match="day_of_month"):
        Parameter.model_validate({"id": "termin.x", "name": "t", "kind": "deadline", "versions": [
            {"valid_from": "2026-01-01", "value": {"day": 20},
             "sources": [{"title": "akt", "url": "https://example.org/a"}],
             "verification": {"checked_at": "2026-01-01"}}]})


def _schema(quote):
    return Version.model_validate({
        "valid_from": "2026-01-01",
        "value": {"system_code": "JPK_EWP (4)", "xsd_url": "http://crd.gov.pl/wzor/1/schemat.xsd"},
        "sources": [{"title": "rejestr", "url": "https://crd.gov.pl/wzor/1/wyroznik.xml",
                     "quote": "http://crd.gov.pl/wzor/1/schemat.xsd", "confirms": ["xsd_url"]},
                    {"title": "plik", "url": "https://crd.gov.pl/wzor/1/schemat.xsd",
                     "quote": quote, "confirms": ["xsd_url", "system_code"]}],
        "verification": {"checked_at": "2026-01-01"}})


def test_schema_file_confirms_its_own_address_only_with_system_code():
    assert "xsd_url" not in _schema("JPK_EWP (4)")._unconfirmed_fields()
    with pytest.raises(ValueError, match="kodem systemowym"):
        _schema("Nagłówek JPK_EWP")


def test_value_that_leaves_its_use_open_names_where_it_is_described():
    v = _version(agent_check="2026-01-02")
    linked = Version.model_validate({**v.model_dump(mode="json"), "not_covered": "podstawy limitu",
                                     "see_also": ["zasada.ulga_na_start"]})
    assert linked.confidence()["level"] == "wysoka"
    with pytest.raises(ValueError, match="nie rozstrzyga"):
        Parameter.model_validate({"id": "test.wartosc", "name": "t", "versions": [
            {**v.model_dump(mode="json"), "not_covered": "podstawy limitu"}]})
    with pytest.raises(ValueError, match="nie rozstrzyga"):
        Version.model_validate({**v.model_dump(mode="json"), "see_also": ["zasada.ulga_na_start"]})


def test_see_also_must_point_to_another_known_parameter():
    s = Store()
    for ref in ("brak.takiego", "test.wartosc"):
        p = Parameter.model_validate({"id": "test.wartosc", "name": "t", "versions": [
            {**_version(agent_check="2026-01-02").model_dump(mode="json"),
             "not_covered": "sposobu stosowania", "see_also": [ref]}]})
        s.params[p.id] = p
        with pytest.raises(ValueError, match="odsyłacz"):
            s._check_rule_refs()


def _rule(*sources):
    return Version.model_validate({
        "valid_from": "2026-01-01",
        "value": {"steps": [{"text": "a", "uses": [], "basis": "art. 1"},
                            {"text": "b", "uses": [], "basis": "art. 2"}]},
        "sources": list(sources),
        "verification": {"checked_at": "2026-01-01", "agent_check": "2026-01-02"}})


def test_rule_can_be_confirmed_step_by_step():
    act = {"title": "akt", "url": "https://example.org/akt", "quote": "q",
           "confirms": ["step_1", "step_2", "period"]}
    mf = {"title": "MF", "url": "https://example.org/mf", "quote": "q", "confirms": ["step_1"]}
    zus = {"title": "ZUS", "url": "https://example.org/zus", "quote": "q", "confirms": ["step_2"]}
    partial = _rule(act, mf)
    assert partial.confidence()["level"] == "niska"
    assert partial.confidence()["unconfirmed_fields"] == ["step_2"]
    full = _rule(act, mf, zus)
    assert full.confidence()["level"] == "wysoka"
    assert full.confidence()["unconfirmed_fields"] == []


def test_rule_step_confirms_must_name_existing_steps():
    with pytest.raises(ValueError, match="nieznane pola: step_3"):
        _rule({"title": "akt", "url": "https://example.org/akt", "quote": "q", "confirms": ["step_3"]})


def _crwde(valid_from, valid_to=None, nr="2026/01/01/2", period=True):
    url = f"http://crd.gov.pl/wzor/{nr}/schemat.xsd"
    card = ["form", "period"] if period else ["form"]
    return {"valid_from": valid_from, "valid_to": valid_to,
            "value": {"form": "PIT-X", "system_code": "PITX (1)", "schema_version": "1-0E", "xsd_url": url},
            "sources": [{"title": "wyróżnik", "url": f"https://crd.gov.pl/wzor/{nr}/wyroznik.xml",
                         "quote": f"PIT-X(1) od dnia {valid_from} {url}", "confirms": card + ["xsd_url"]},
                        {"title": "MF", "url": "https://example.org/mf", "quote": "PIT-X", "confirms": ["form"]},
                        {"title": "plik", "url": f"https://crd.gov.pl/wzor/{nr}/schemat.xsd",
                         "quote": "kodSystemowy PITX (1) wersjaSchemy 1-0E",
                         "confirms": ["xsd_url", "system_code", "schema_version"]}],
            "verification": {"checked_at": "2026-01-01"}}


def test_crwde_chain_confirms_code_version_and_period():
    assert Version.model_validate(_crwde("2026-01-01"))._unconfirmed_fields() == []
    # Wyróżnik innego wzoru niż adres schematu nie potwierdza okresu.
    other = _crwde("2026-01-01")
    other["sources"][0]["url"] = "https://crd.gov.pl/wzor/2026/01/01/9/wyroznik.xml"
    assert Version.model_validate(other)._unconfirmed_fields() == ["period"]


def test_crwde_closed_version_end_follows_next_version():
    def param(*versions):
        return Parameter.model_validate({"id": "schemat.x", "name": "x", "versions": list(versions)})
    p = param(_crwde("2025-01-01", "2025-12-31", nr="2025/01/01/1"), _crwde("2026-01-01"))
    assert [v._unconfirmed_fields() for v in p.versions] == [[], []]
    # Bez następnej wersji albo z luką koniec okresu nie ma potwierdzenia.
    assert param(_crwde("2025-01-01", "2025-12-31", nr="2025/01/01/1")).versions[0]._unconfirmed_fields() == ["period"]
    gap = param(_crwde("2025-01-01", "2025-11-30", nr="2025/01/01/1"), _crwde("2026-01-01"))
    assert gap.versions[0]._unconfirmed_fields() == ["period"]
    unconfirmed_next = param(_crwde("2025-01-01", "2025-12-31", nr="2025/01/01/1"), _crwde("2026-01-01", period=False))
    assert unconfirmed_next.versions[0]._unconfirmed_fields() == ["period"]


def test_rule_describes_what_it_leaves_out_without_confirming_it():
    act = {"title": "akt", "url": "https://example.org/akt", "quote": "q",
           "confirms": ["step_1", "step_2"]}
    mf = {"title": "MF", "url": "https://example.org/mf", "quote": "q", "confirms": ["step_1", "step_2"]}
    v = _rule(act, mf)
    p = Parameter.model_validate({"id": "zasada.test", "name": "t", "kind": "rule", "versions": [
        {**v.model_dump(mode="json"), "not_covered": "korekt deklaracji (art. 3)"}]})
    level = p.versions[0].confidence()
    assert level["level"] == "wysoka" and level["unconfirmed_fields"] == []


def test_notes_describe_current_state_not_edit_history():
    """Notatka opisuje obecny stan wersji; historia edycji danych idzie do PR (CLAUDE.md)."""
    import re
    history = re.compile(r"\bpoprawk[aię]\b|weryfikator|agent_check|notatk\w* (?:błędnie|nie przesądza już)"
                         r"|wcześniej (?:zastrzega\w*|przesądza\w*|opisywa\w*|powoływa\w*|wpisan\w*)"
                         r"|nie zastrzega już", re.I)
    bad = [f"{p.id} {v.valid_from}: {m[0]}" for p in Store().params.values() for v in p.versions
           if v.note and (m := history.search(v.note))]
    assert not bad, "historia edycji w notatkach (opisz ją w PR, w notatce zostaw „Korekta z …: zmienione …”):\n" + "\n".join(bad)


def _second(*sources):
    return Version.model_validate({
        "valid_from": "2026-01-01", "value": 1, "sources": list(sources),
        "verification": {"checked_at": "2026-01-01", "agent_check": "2026-01-02"}})


def test_second_source_needs_its_own_quote_and_another_document():
    act = {"title": "akt", "url": "https://example.org/1", "quote": "wynosi 1 %"}
    assert "drugie_zrodlo" not in _second(              # komunikat bez cytatu
        act, {"title": "komunikat", "url": "https://example.org/2", "kind": "control"}).confidence()["evidence"]
    assert "drugie_zrodlo" not in _second(              # to samo źródło, które dało cytat
        {**act, "independent": True}).confidence()["evidence"]
    assert "drugie_zrodlo" not in _second(              # ten sam dokument drugi raz
        act, {"title": "akt", "url": "https://example.org/1", "quote": "1 %", "kind": "control"}
    ).confidence()["evidence"]
    assert _second(act, {"title": "ustawa", "url": "https://example.org/3", "quote": "1 %",
                         "independent": True}).confidence()["level"] == "wysoka"
    assert _second(act, {"title": "komunikat", "url": "https://example.org/2", "quote": "1 %",
                         "kind": "control"}).confidence()["level"] == "wysoka"


def _applies(applies_to):
    return Parameter.model_validate({"id": "p.x", "name": "x", "applies_to": applies_to, "versions": [
        {"valid_from": "2026-01-01", "value": 1, "sources": [{"title": "akt", "url": "https://example.org/1"}],
         "verification": {"checked_at": "2026-01-01"}}]})


def test_applies_to_must_name_profile_fields_and_their_values():
    _applies({"tax_form": ["ryczalt"], "zus": ["pelny"]})
    with pytest.raises(ValueError, match="tax_fom"):
        _applies({"tax_fom": ["ryczalt"]})
    with pytest.raises(ValueError, match="ryczal"):
        _applies({"tax_form": ["ryczal"]})


def test_duplicate_yaml_key_is_rejected(tmp_path):
    from fikus.store import load_yaml
    f = tmp_path / "x.yaml"
    f.write_text("- id: a\n  name: b\n  name: c\n", encoding="utf-8")
    with pytest.raises(ValueError, match="powtórzony klucz 'name'"):
        load_yaml(f)


def test_boolean_value_is_rejected():
    with pytest.raises(ValueError, match="logiczna"):
        _version().model_validate({"valid_from": "2026-01-01", "value": True,
                                   "sources": [{"title": "x", "url": "https://example.org/a"}],
                                   "verification": {"checked_at": "2026-01-01"}})


def test_expert_answer_link_must_be_https():
    from fikus.model import Expert
    e = Expert.model_validate({"name": "doradca podatkowy", "answered_at": "2026-11-27", "basis": "art. 1",
                               "url": "https://github.com/tmierzwa/fikus/discussions/1"})
    assert e.url.startswith("https://")
    with pytest.raises(ValueError, match="https"):
        Expert.model_validate({"name": "x", "answered_at": "2026-11-27", "basis": "b", "url": "http://x"})


def _cutoff(valid_to=None, end_docs=0):
    act = {"title": "akt", "url": "https://example.org/akt", "quote": "q", "confirms": ["a"]}
    mf = {"title": "MF", "url": "https://example.org/mf", "quote": "q", "kind": "control", "confirms": ["a"]}
    ends = [{"title": f"r{i}", "url": f"https://example.org/r{i}", "quote": "do dnia", "confirms": ["period"]}
            for i in range(end_docs)]
    return Version.model_validate({"valid_from": "2024-01-01", "valid_to": valid_to, "value": {"a": 1},
                                   "sources": [act, mf, *ends],
                                   "verification": {"checked_at": "2026-01-01", "agent_check": "2026-01-02"}})


def test_cutoff_start_needs_no_confirmation_but_end_does():
    assert _cutoff()._unconfirmed_fields() == []
    assert _cutoff("2028-12-31")._unconfirmed_fields() == ["period"]
    assert _cutoff("2028-12-31", end_docs=2)._unconfirmed_fields() == []
    later = Version.model_validate({**_cutoff().model_dump(mode="json"), "valid_from": "2024-01-02"})
    assert later._unconfirmed_fields() == ["period"]


# Odesłania w krokach zasad, którym brakuje wersji na dzień początku zasady. Pozycję usuwasz,
# gdy powstanie brakująca wersja parametru (albo zasada zacznie się później); nowych nie dopisujesz.
ZNANE_BRAKI_ODESLAN = {
    ("zasada.malzonkowie_wspolne_opodatkowanie", date(2025, 1, 1), "zasada.skala_podatek"),
    ("zasada.samotny_rodzic_opodatkowanie", date(2025, 1, 1), "zasada.skala_podatek"),
    ("zasada.dane_autoryzujace", date(2026, 4, 1), "zasada.jpk_pd_pkpir"),
    ("zasada.dane_autoryzujace", date(2026, 6, 16), "zasada.jpk_pd_pkpir"),
    ("zasada.przesuniecie_terminu", date(2024, 1, 1), "kalendarz.dni_wolne"),
    ("zasada.ryczalt_zdrowotna_prog", date(2027, 1, 1), "zdrowotna.ryczalt.skladka"),
    ("zasada.ryczalt_zdrowotna_prog_poprzedni_rok", date(2027, 1, 1), "zdrowotna.ryczalt.skladka"),
    ("zasada.ryczalt_podstawa", date(2024, 1, 1), "zus.stawka.emerytalna"),
    ("zasada.ryczalt_podstawa", date(2024, 1, 1), "zus.stawka.rentowa"),
    ("zasada.ryczalt_podstawa", date(2024, 1, 1), "zus.stawka.chorobowa"),
    ("zasada.ryczalt_podstawa", date(2024, 1, 1), "zus.stawka.wypadkowa_do_9"),
    ("zasada.ryczalt_podstawa", date(2024, 1, 1), "zdrowotna.ryczalt.skladka"),
    ("zasada.dra_obowiazek", date(2024, 11, 1), "schemat.zus_dra"),
    ("zasada.dra_obowiazek", date(2024, 11, 1), "zasada.roczne_rozliczenie_zdrowotnej"),
    ("zasada.roczne_rozliczenie_zdrowotnej", date(2025, 1, 1), "zasada.skala_zdrowotna"),
    ("zasada.roczne_rozliczenie_zdrowotnej", date(2025, 1, 1), "zasada.liniowy_zdrowotna"),
    ("zasada.roczne_rozliczenie_zdrowotnej", date(2025, 1, 1), "schemat.zus_dra"),
}


def test_rule_uses_have_version_at_rule_start():
    """Każdy parametr z uses ma wersję obowiązującą w dniu początku wersji zasady."""
    braki = set()
    for p in store.params.values():
        if p.kind != "rule":
            continue
        for v in p.versions:
            for step in v.value.get("steps", []):
                for u in step.get("uses", []):
                    if not any(x.covers(v.valid_from) for x in store.params[u].versions):
                        braki.add((p.id, v.valid_from, u))
    assert braki - ZNANE_BRAKI_ODESLAN == set(), "nowe odesłania bez wersji"
    assert ZNANE_BRAKI_ODESLAN - braki == set(), "usuń z listy pozycje, które już mają wersję"


def test_store_get_keeps_its_shape():
    # Staffkey korzysta z Store.get jako z biblioteki (decyzja z 28 listopada 2026 r.): klucze się nie zmieniają.
    from datetime import date as _date
    r = Store().get("zdrowotna.minimum", _date(2026, 11, 15))
    assert set(r) == {"id", "found", "name", "unit", "value", "valid_from", "valid_to", "sources", "confidence",
                      "verification", "note", "not_covered", "see_also"}
    assert set(Store().get("zdrowotna.minimum", _date(2020, 1, 1))) == {"id", "found", "reason"}


_HIDDEN = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f​-‏‪-‮⁠-⁤﻿]")
_MARKUP = re.compile(r"<[A-Za-z/!]|\]\(")


def test_free_text_has_no_hidden_characters_or_markup():
    # Tekst z danych trafia do modelu: bez znaków niewidocznych, HTML i linków markdown, w których
    # dałoby się ukryć polecenie (MCP: oczyszczanie wyników narzędzi).
    for p in Store().params.values():
        texts = [("name", p.name)]
        for v in p.versions:
            texts += [("note", v.note), ("not_covered", v.not_covered),
                      ("open_issue", v.verification.open_issue)]
            texts += [("source.title", s.title) for s in v.sources]
            if p.kind == "rule":
                texts += [("step", s.get("text")) for s in v.value["steps"]]
        for field, text in texts:
            if text:
                assert not _HIDDEN.search(text), f"{p.id} {field}: znak niewidoczny"
                assert not _MARKUP.search(text), f"{p.id} {field}: znacznik HTML albo link markdown"


def test_gtu_rule_confirms_every_step():
    # Staffkey proponuje oznaczenia GTU z tej zasady: każdy krok ma dwa dokumenty, w tym źródło pierwotne.
    # Od 2027 r. numery pozycji załącznika nr 15 (GTU_05, GTU_06 i GTU_08) podaje na razie tylko rozporządzenie.
    v2026, v2027 = store.params["zasada.jpk_v7_gtu"].versions
    assert v2026._unconfirmed_fields() == []
    assert v2027._unconfirmed_fields() == ["step_5", "step_6"]


def test_gtu_rule_follows_new_annex_15_from_2027():
    # Załącznik nr 15 do ustawy o VAT ma od 1 stycznia 2027 r. nowe numery pozycji (Dz.U. 2026 poz. 1270 i 1811).
    def steps(d):
        return " ".join(s["text"] for s in store.get("zasada.jpk_v7_gtu", d)["value"]["steps"])
    assert "poz. 79–91" in steps(date(2026, 12, 31)) and "poz. 7, 9–11, 67 i 74" in steps(date(2027, 1, 1))
    assert "poz. 79–91" not in steps(date(2027, 1, 1))


def test_gtu_rule_starts_in_february_2026():
    assert store.get("zasada.jpk_v7_gtu", date(2026, 1, 31))["found"] is False


def test_bank_statement_rules_name_their_open_questions():
    # Staffkey czyta wyciąg bankowy według tych zasad; otwarte pytania muszą być widoczne w wyniku.
    for pid, question in [("zasada.przychod_w_walucie", "P83"), ("zasada.koszty_bankowe", "P84")]:
        r = store.get(pid, date(2026, 11, 30))
        assert r["found"] and question in r["confidence"]["open_issue"], pid
    r = store.get("zasada.odsetki_rachunek_firmowy", date(2026, 11, 30))
    assert r["found"] and not r["confidence"]["open_issue"]


ZBIEG = ("zasada.zus_zbieg_umowa_o_prace", "zasada.zus_zbieg_umowa_zlecenia", "zasada.zus_zbieg_skladki")


def test_zbieg_tytulow_rules_link_each_other():
    # Klient ustala na tych zasadach, z którego tytułu ubezpieczenia społeczne są obowiązkowe, gdy obok działalności
    # jest umowa o pracę albo umowa zlecenia (na przykład zlecenie w grudniu 2026 r. i etat od stycznia 2027 r.).
    for pid in ZBIEG:
        r = store.get(pid, date(2027, 1, 31))
        # Zasada zbiegu z umową o pracę zaczyna się w dacie odcięcia (decyzja opiekuna z 7 grudnia 2026 r.).
        start = "2024-01-01" if pid == "zasada.zus_zbieg_umowa_o_prace" else "2026-01-01"
        assert r["found"] and r["valid_from"] == start, pid
        assert set(ZBIEG) - {pid} <= set(r["see_also"]), pid
        assert "art. 36" in r["not_covered"], pid
        before = date(2023, 12, 31) if pid == "zasada.zus_zbieg_umowa_o_prace" else date(2025, 12, 31)
        assert store.get(pid, before)["found"] is False, pid


def test_zbieg_z_umowa_o_prace_rule():
    r = store.get("zasada.zus_zbieg_umowa_o_prace", date(2027, 1, 31))
    steps = r["value"]["steps"]
    bases = " ".join(s["basis"] for s in steps)
    assert "art. 9 ust. 1 " in bases and "art. 9 ust. 1a" in bases
    assert "art. 8" in r["not_covered"]
    # Niepełny miesiąc zatrudnienia bez zagwarantowanego minimalnego wynagrodzenia to otwarte pytanie (P81 (4)).
    assert r["confidence"]["level"] == "niska" and "P81" in r["confidence"]["open_issue"]
    assert [i for i, s in enumerate(steps, 1) if "otwarte pytanie do eksperta" in s["text"]] == [3]


def test_zbieg_z_umowa_zlecenia_rule():
    r = store.get("zasada.zus_zbieg_umowa_zlecenia", date(2026, 12, 31))
    steps = r["value"]["steps"]
    bases = " ".join(s["basis"] for s in steps)
    assert "art. 9 ust. 2a i 2c" in bases and "art. 13 pkt 2" in bases
    assert "zasada.maly_zus_plus" in r["see_also"]
    # Zakres zastrzeżenia z art. 9 ust. 2c przy podstawie preferencyjnej to otwarte pytanie (P82).
    assert r["confidence"]["level"] == "niska" and "P82" in r["confidence"]["open_issue"]
    assert [i for i, s in enumerate(steps, 1) if "otwarte pytanie do eksperta" in s["text"]] == [3]


def test_zbieg_skladki_rule():
    r = store.get("zasada.zus_zbieg_skladki", date(2027, 1, 31))
    steps = r["value"]["steps"]
    bases = " ".join(s["basis"] for s in steps)
    for art in ("art. 66 ust. 1", "art. 82 ust. 1", "art. 259", "art. 18c ust. 11c", "art. 265 ust. 1"):
        assert art in bases, art
    assert {"zasada.zus_fundusz_pracy", "zasada.liniowy_zdrowotna", "zasada.skala_zdrowotna",
            "zus.kod.tytul_ubezpieczenia"} <= set(r["see_also"])
    # Kod tytułu w ZUS DRA przy samej składce zdrowotnej z działalności jest otwartym pytaniem: pewność niska.
    assert r["confidence"]["level"] == "niska" and "P81" in r["confidence"]["open_issue"]
    assert [i for i, s in enumerate(steps, 1) if "otwarte pytanie do eksperta" in s["text"]] == [5, 6]


def test_zbieg_tytulow_answers_stay_small():
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from test_server import _text_len
    for pid in ZBIEG:
        assert _text_len("get_parameter", {"id": pid, "as_of": "2027-01-31"}) <= 25000, pid


@pytest.mark.parametrize(("param_id", "gazette"), [
    ("zasada.jpk_pd_pkpir", 1695),
    ("zasada.jpk_pd_ryczalt", 1697),
])
def test_jpk_fixed_asset_relief_preserves_ledger_phase_in(param_id, gazette):
    change = date(2026, 12, 16)
    old = store.get(param_id, date(2026, 12, 15))
    assert str(old["valid_to"]) == "2026-12-15"
    for as_of in (change, date(2027, 1, 1), date(2028, 12, 31), date(2029, 1, 1)):
        current = store.get(param_id, as_of)
        assert str(current["valid_from"]) == "2026-12-16"
        ledger, monthly, other, relief = current["value"]["steps"]
        assert "środków trwałych" in ledger["text"]       # obowiązek z ustawy zostaje, zwolnienie to wyjątek
        assert "po 31 grudnia 2025 r." in monthly["text"]
        assert "VAT kwartalnie" in other["text"] and "po 31 grudnia 2026 r." in other["text"]
        assert "Za lata 2026–2028" in relief["text"] and "kroku 1" in relief["text"]
        assert str(gazette) in relief["basis"]
        assert "P19" in monthly["text"] and "za lata 2026–2028 obejmuje" in monthly["text"]
        assert "za lata 2026–2028 obejmuje" in other["text"]
        assert any(s["url"].endswith(f"/{gazette}/ogl") and s.get("article") == "§ 2" for s in current["sources"])
