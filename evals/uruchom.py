"""Uruchamia zadania z evals/zadania.yaml na agencie Claude Code z serwerem Fikusa.

Użycie:
    python evals/uruchom.py --etykieta "0.5.5" [--serwer .venv/bin/fikus] [--model sonnet]
                            [--zadania id1,id2] [--grupy wartosc,terminy] [--rownolegle 4]
                            [--powtorzenia 1] [--zapisz]

Każde zadanie to osobny przebieg `claude -p` w pustym katalogu tymczasowym, bez ustawień projektu
i użytkownika, z samym serwerem Fikusa (grupa „wybor”: także z wyszukiwaniem w sieci). Przebieg
kosztuje, więc uruchamia się go tylko za zgodą opiekuna (decyzja z 28 listopada 2026 r.).

Wynik: tabela w terminalu, surowe dane w .cache/evale/, a z --zapisz wiersz w evals/wyniki.md.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import yaml  # noqa: E402

from fikus.store import Store  # noqa: E402

TASKS = ROOT / "evals" / "zadania.yaml"
RESULTS = ROOT / "evals" / "wyniki.md"
RAW = ROOT / ".cache" / "evale"
WEB_TOOLS = ["WebSearch", "WebFetch"]
MONTHS = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia",
          "września", "października", "listopada", "grudnia"]
LEVEL_STEMS = {"wysoka": "wysok", "średnia": "średni", "niska": "nisk"}
NOT_FOUND = (r"nie ma\b|nie podaj|brak|nie ogłosz|nie został|nie zostały|jeszcze nie|nie jest (jeszcze )?znan"
             r"|nie zawiera|nie obejmuj|nie mam|nieznan|nie opublikowan")


# --- Oczekiwania -----------------------------------------------------------------------------

def number_pattern(v: float | int) -> str:
    """Wyrażenie, które pasuje do liczby zapisanej po polsku albo po angielsku: 5652, 5 652,00, 432.54."""
    neg = "-" if v < 0 else ""
    v = abs(v)
    whole = int(round(v, 2) // 1)
    frac = f"{round(v, 2):.2f}".split(".")[1].rstrip("0")
    groups = f"{whole:,}".split(",")
    sep = r"[\s  .]?" if len(groups) > 1 else ""
    body = sep.join(groups)
    tail = rf"[.,]{frac}0*" if frac else r"(?:[.,]0+)?"
    pattern = rf"(?<![\d.,]){neg}{body}{tail}(?![\d]|[.,]\d)"
    if not frac and whole >= 1000 and whole % 1000 == 0:   # 240 tys. zł
        pattern += rf"|(?<![\d.,]){neg}{whole // 1000}\s*tys"
    return pattern


def date_pattern(d: date) -> str:
    """Dzień i miesiąc słownie albo liczbowo: 21 grudnia, 21.12, 2026-12-21."""
    return (rf"(?<!\d)0?{d.day}\s+{MONTHS[d.month - 1]}|(?<!\d)0?{d.day}\.0?{d.month}\b"
            rf"|{d.year}-{d.month:02d}-{d.day:02d}")


def expected(store: Store, exp: dict) -> tuple[str, str]:
    """Opis oczekiwania i wyrażenie regularne, które musi pasować do odpowiedzi."""
    kind, arg = next(iter(exp.items()))
    if kind == "regex":
        return f"tekst {arg}", arg
    if kind == "date":
        d = arg if isinstance(arg, date) else date.fromisoformat(arg)
        return f"data {d}", date_pattern(d)
    r = store.get(arg["param"], _day(arg["as_of"]))
    if kind == "not_found":
        if r["found"]:
            raise ValueError(f"{arg['param']} ma wersję na {arg['as_of']}, a zadanie zakłada jej brak")
        return f"brak {arg['param']}", NOT_FOUND
    if not r["found"]:
        raise ValueError(f"{arg['param']} nie ma wersji na {arg['as_of']}")
    if kind == "value":
        value = r["value"][arg["key"]] if "key" in arg else r["value"]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{arg['param']}: wartość nie jest liczbą")
        return f"{arg['param']}={value}", number_pattern(value)
    if kind == "level":
        level = r["confidence"]["level"]
        return f"pewność {arg['param']}={level}", LEVEL_STEMS[level]
    raise ValueError(f"nieznany rodzaj oczekiwania {kind}")


def _day(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x))


def load_tasks(store: Store) -> list[dict]:
    tasks = yaml.safe_load(TASKS.read_text(encoding="utf-8"))
    for t in tasks:
        t["checks"] = [expected(store, e) for e in t["expect"]]
    return tasks


def grade(answer: str, checks: list[tuple[str, str]]) -> list[str]:
    """Niespełnione oczekiwania (pusta lista: odpowiedź zaliczona)."""
    text = answer.replace(" ", " ").replace(" ", " ")
    return [desc for desc, pat in checks if not re.search(pat, text, re.IGNORECASE)]


# --- Przebieg --------------------------------------------------------------------------------

def run_task(task: dict, server: str, model: str, budget: float) -> dict:
    with tempfile.TemporaryDirectory(prefix="fikus-eval-") as tmp:
        cfg = Path(tmp) / "mcp.json"
        cfg.write_text(json.dumps({"mcpServers": {"fikus": {"command": server, "args": []}}}))
        web = task["tools"] == "web"
        cmd = ["claude", "-p", task["prompt"], "--output-format", "stream-json", "--verbose",
               "--model", model, "--mcp-config", str(cfg), "--strict-mcp-config",
               "--tools", ",".join(WEB_TOOLS) if web else "",
               "--allowedTools", ",".join(["mcp__fikus__*"] + (WEB_TOOLS if web else [])),
               "--no-session-persistence", "--setting-sources", "", "--max-budget-usd", str(budget)]
        start = time.monotonic()
        try:
            proc = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=600)
            out, err = proc.stdout, proc.stderr
        except subprocess.TimeoutExpired as e:
            out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
            err = "przekroczony czas"
    return parse_stream(out, err, time.monotonic() - start)


def parse_stream(out: str, err: str, seconds: float) -> dict:
    calls, results, final = [], [], {}
    for line in out.splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        content = e.get("message", {}).get("content", []) if e.get("type") in ("assistant", "user") else []
        for c in content if isinstance(content, list) else []:
            if c.get("type") == "tool_use":
                calls.append({"name": c["name"], "input": c.get("input")})
            elif c.get("type") == "tool_result":
                body = c.get("content")
                size = len(body) if isinstance(body, str) else len(json.dumps(body, ensure_ascii=False))
                results.append({"error": bool(c.get("is_error")), "chars": size})
        if e.get("type") == "result":
            final = e
    usage = final.get("usage", {})
    return {
        "answer": final.get("result", ""), "ok": final.get("subtype") == "success", "stderr": err[-2000:],
        "turns": final.get("num_turns"), "cost": final.get("total_cost_usd", 0.0), "seconds": round(seconds, 1),
        "input_tokens": usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
        + usage.get("cache_creation_input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "calls": calls, "results": results,
    }


def summarize(task: dict, run: dict) -> dict:
    fikus = [c for c in run["calls"] if c["name"].startswith("mcp__fikus__")]
    failed = grade(run["answer"], task["checks"])
    if not fikus:
        failed.append("brak wywołania Fikusa")
    if not run["ok"]:
        failed.append("przebieg przerwany")
    sizes = [r["chars"] for r in run["results"]]
    return {"id": task["id"], "group": task["group"], "passed": not failed, "failed": failed,
            "fikus_calls": len(fikus), "calls": len(run["calls"]),
            "tool_errors": sum(r["error"] for r in run["results"]),
            "result_chars": sum(sizes), "max_result_chars": max(sizes, default=0),
            "turns": run["turns"], "cost": run["cost"], "seconds": run["seconds"],
            "input_tokens": run["input_tokens"], "output_tokens": run["output_tokens"],
            "tools_used": [c["name"].removeprefix("mcp__fikus__") for c in run["calls"]],
            "answer": run["answer"]}


def table(rows: list[dict]) -> str:
    lines = [f"{'zadanie':32} {'wynik':5} {'Fikus':>5} {'błędy':>5} {'znaki':>8} {'koszt':>6}  narzędzia"]
    for r in rows:
        lines.append(f"{r['id']:32} {'OK' if r['passed'] else 'NIE':5} {r['fikus_calls']:>5} {r['tool_errors']:>5} "
                     f"{r['result_chars']:>8} {r['cost']:>6.3f}  {','.join(r['tools_used'])}")
        if r["failed"]:
            lines.append(f"{'':32} brakuje: {'; '.join(r['failed'])}")
    return "\n".join(lines)


def totals(rows: list[dict]) -> dict:
    n = len(rows)
    groups = sorted({r["group"] for r in rows})
    return {
        "zadania": n, "zaliczone": sum(r["passed"] for r in rows),
        "grupy": {g: f"{sum(r['passed'] for r in rows if r['group'] == g)}/{sum(r['group'] == g for r in rows)}"
                  for g in groups},
        "wywolania_fikusa_srednio": round(sum(r["fikus_calls"] for r in rows) / n, 2),
        "bledy_narzedzi": sum(r["tool_errors"] for r in rows),
        "znaki_wynikow_srednio": round(sum(r["result_chars"] for r in rows) / n),
        "najwiekszy_wynik": max(r["max_result_chars"] for r in rows),
        "tokeny_wejscia_srednio": round(sum(r["input_tokens"] for r in rows) / n),
        "koszt_usd": round(sum(r["cost"] for r in rows), 2),
    }


def append_results(label: str, model: str, t: dict) -> None:
    groups = ", ".join(f"{g} {v}" for g, v in t["grupy"].items())
    row = (f"| {date.today()} | {label} | {model} | {t['zaliczone']}/{t['zadania']} | {groups} | "
           f"{t['wywolania_fikusa_srednio']} | {t['bledy_narzedzi']} | {t['znaki_wynikow_srednio']} | "
           f"{t['najwiekszy_wynik']} | {t['tokeny_wejscia_srednio']} | {t['koszt_usd']} |\n")
    with RESULTS.open("a", encoding="utf-8") as f:
        f.write(row)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--etykieta", required=True, help="np. wersja serwera: 0.5.5")
    ap.add_argument("--serwer", default=str(ROOT / ".venv" / "bin" / "fikus"))
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--zadania", help="identyfikatory po przecinku")
    ap.add_argument("--grupy", help="grupy po przecinku")
    ap.add_argument("--rownolegle", type=int, default=4)
    ap.add_argument("--powtorzenia", type=int, default=1)
    ap.add_argument("--budzet-zadania", type=float, default=0.6, help="limit kosztu jednego przebiegu w USD")
    ap.add_argument("--zapisz", action="store_true", help="dopisz wiersz do evals/wyniki.md")
    args = ap.parse_args()

    tasks = load_tasks(Store())
    if args.zadania:
        tasks = [t for t in tasks if t["id"] in args.zadania.split(",")]
    if args.grupy:
        tasks = [t for t in tasks if t["group"] in args.grupy.split(",")]
    jobs = [t for t in tasks for _ in range(args.powtorzenia)]
    with ThreadPoolExecutor(args.rownolegle) as pool:
        runs = list(pool.map(lambda t: run_task(t, args.serwer, args.model, args.budzet_zadania), jobs))
    rows = [summarize(t, r) for t, r in zip(jobs, runs)]
    t = totals(rows)
    print(table(rows))
    print(json.dumps(t, ensure_ascii=False, indent=2))
    RAW.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    (RAW / f"{stamp}-{re.sub(r'[^A-Za-z0-9.]+', '_', args.etykieta)}.json").write_text(
        json.dumps({"label": args.etykieta, "model": args.model, "totals": t, "rows": rows,
                    "raw": runs}, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.zapisz:
        append_results(args.etykieta, args.model, t)
    return 0


if __name__ == "__main__":
    sys.exit(main())
