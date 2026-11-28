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
GROUPS = {"wartosc", "terminy", "pewnosc", "schemat", "brak", "wybor"}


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
    (240000, ["240 000 zł", "240000", "240 tys. zł"], ["2400000", "24 000"]),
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
    for s in ["do 21 grudnia 2026", "21.12.2026", "2026-12-21", "do 21.12"]:
        assert re.search(pat, s, re.I), s
    for s in ["1 grudnia", "21 listopada", "121.12", "2026-12-22"]:
        assert not re.search(pat, s, re.I), s


def test_grade_requires_every_expectation():
    checks = [("a", r"432,54"), ("b", "nisk")]
    assert uruchom.grade("432,54 zł, pewność niska", checks) == []
    assert uruchom.grade("432,54 zł", checks) == ["b"]


def test_summary_requires_a_fikus_call():
    task = {"id": "x", "group": "wartosc", "checks": [("a", "432")]}
    run = {"answer": "432", "ok": True, "turns": 1, "cost": 0, "seconds": 1, "input_tokens": 0,
           "output_tokens": 0, "calls": [{"name": "WebSearch", "input": {}}], "results": []}
    assert uruchom.summarize(task, run)["failed"] == ["brak wywołania Fikusa"]
