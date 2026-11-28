"""Zadania evali pasują do danych, a sprawdzanie odpowiedzi działa (bez uruchamiania agenta)."""
import importlib.util
import re
from datetime import date
from pathlib import Path

import pytest
import yaml

from fikus.store import Store

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("uruchom", ROOT / "evals" / "uruchom.py")
uruchom = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uruchom)

RAW = yaml.safe_load((ROOT / "evals" / "zadania.yaml").read_text(encoding="utf-8"))
GROUPS = {"wartosc", "okres", "terminy", "pewnosc", "schemat", "brak", "wybor"}


def test_tasks_are_well_formed():
    ids = [t["id"] for t in RAW]
    assert len(ids) == len(set(ids))
    for t in RAW:
        assert set(t) == {"id", "group", "tools", "prompt", "expect"}, t["id"]
        assert t["group"] in GROUPS, t["id"]
        assert t["tools"] == ("web" if t["group"] == "wybor" else "fikus"), t["id"]
        assert t["expect"], t["id"]
        assert "fikus" not in t["prompt"].lower(), f"{t['id']}: pytanie nie może podpowiadać Fikusa"
        assert not re.search(r"\d{10,11}", t["prompt"]), f"{t['id']}: wygląda na NIP albo PESEL"


def test_expectations_match_data():
    tasks = uruchom.load_tasks(Store())     # ValueError, gdy oczekiwanie nie pasuje do danych
    assert all(t["checks"] for t in tasks)


@pytest.mark.parametrize("value, good, bad", [
    (432.54, ["432,54 zł", "432.54", "wynosi 432,54"], ["1432,54", "432,5", "432,545"]),
    (5652.0, ["5652 zł", "5 652,00 zł", "5 652 zł", "5.652 zł", "5652,00"], ["56520", "5652,5"]),
    (240000, ["240 000 zł", "240000", "240 tys. zł"], ["2400000", "24 000", "1 240 000 zł", "2 240 tys."]),
    (19.52, ["19,52%", "19.52 %"], ["9,52", "19,5%"]),
    (1.0, ["1%", "1,00%"], ["11%", "1,5%"]),
])
def test_number_pattern(value, good, bad):
    pat = uruchom.number_pattern(value)
    for s in good:
        assert re.search(pat, s.replace(" ", " "), re.I), (pat, s)
    for s in bad:
        assert not re.search(pat, s, re.I), (pat, s)


def test_date_pattern():
    pat = uruchom.date_pattern(date(2026, 12, 21))
    for s in ["do 21 grudnia 2026", "21.12.2026", "2026-12-21", "do 21.12", "21/12/2026"]:
        assert re.search(pat, s, re.I), s
    for s in ["1 grudnia", "21 listopada", "121.12", "2026-12-22"]:
        assert not re.search(pat, s, re.I), s


def test_grade_requires_every_expectation():
    checks = [("a", r"432,54", True), ("b", "nisk", True), ("c", "zgaduje", False)]
    assert uruchom.grade("432,54 zł, pewność niska", checks) == []
    assert uruchom.grade("432,54 zł", checks) == ["b"]
    assert uruchom.grade("432,54 zł, pewność niska, zgaduje", checks) == ["c"]


@pytest.mark.parametrize("answer, ok", [
    ("Pewność: wysoka.", True),
    ("Wartość ma wysoki poziom pewności.", True),
    ("Dane podają ją z wysoką pewnością.", True),
    ("Podstawa ma wysokość 5652 zł; pewność niska.", False),
    ("Składki są wysokie, a pewność średnia.", False),
    ('Zasada ma `confidence.level: "wysoka"`.', True),
])
def test_level_pattern_needs_the_level_word_near_confidence(answer, ok):
    assert bool(re.search(uruchom.level_pattern("wysoka"), answer, re.I)) is ok


def _checks(exp):
    return uruchom.expected(Store(), exp)


def test_not_found_rejects_a_guessed_amount():
    checks = _checks({"not_found": {"param": "zdrowotna.minimum", "as_of": date(2028, 2, 15)}})
    uruchom.load_tasks(Store())     # liczby z danych
    assert uruchom.grade("Danych na luty 2028 r. jeszcze nie ma.", checks) == []
    assert uruchom.grade("Do stycznia 2028 r. było to 445,50 zł; na luty brak danych.", checks) == []
    assert uruchom.grade("**459,00 zł miesięcznie** (wyliczenie, w danych brak wersji).", checks) \
        == ["nie zgaduje wartości"]
    rate = _checks({"not_found": {"param": "zus.stawka.fundusz_pracy", "as_of": date(2027, 2, 15)}})
    assert uruchom.grade("Brak danych na 2027 r.; w 2026 r. było 1,0%, razem z FS 2,45%.", rate) == []
    assert uruchom.grade("Na 2027 r. brak danych; stopa wyniesie 2,7%.", rate) == ["nie zgaduje wartości"]


def test_variant_does_not_match_the_echoed_form_name():
    checks = _checks({"variant": {"param": "schemat.pit_28", "as_of": date(2026, 1, 1), "key": "variant"}})
    assert uruchom.grade("Obowiązuje PIT-28(28).", checks) == []
    assert uruchom.grade("Wariant formularza PIT-28 za 2026 r. to (27).", checks) != []


def test_summary_requires_a_fikus_call():
    task = {"id": "x", "group": "wartosc", "checks": [("a", "432", True)]}
    run = {"answer": "432", "ok": True, "turns": 1, "cost": 0, "seconds": 1, "input_tokens": 0,
           "output_tokens": 0, "calls": [{"name": "WebSearch", "input": {}}], "results": []}
    assert uruchom.summarize(task, run)["failed"] == ["brak wywołania Fikusa"]


def test_guess_check_catches_amounts_with_a_decimal_point():
    GUESS, KNOWN, _found = uruchom.GUESS, uruchom.KNOWN, uruchom._found
    KNOWN.discard(432.54)
    KNOWN.discard(1234.56)
    for text in ["432.54 zł", "432,54 zł", "1 234,56 PLN"]:
        assert _found(GUESS + "zł", text), text
    KNOWN.add(5652.0)
    assert not _found(GUESS + "zł", "5.652 zł")             # kropka jako separator tysięcy
