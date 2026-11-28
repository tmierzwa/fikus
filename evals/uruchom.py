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
# Poziom pewności jako przymiotnik („wysoka”, „niską”, „średni poziom”) blisko słowa „pewność”,
# żeby „wysokość składki” albo „średnio” nie zaliczały odpowiedzi.
LEVEL_WORDS = {"wysoka": r"wysok(?:a|i|iej|ą|im|iego)", "średnia": r"średni(?:a|ej|ą|m|ego)?",
               "niska": r"nisk(?:a|i|iej|ą|im|iego)"}
NOT_FOUND = (r"nie ma\b|nie podaj|brak|nie ogłosz|nie został|nie zostały|jeszcze nie|nie jest (jeszcze )?znan"
             r"|nie zawiera|nie obejmuj|nie mam|nieznan|nie opublikowan")
AMOUNTS = {"zł": r"(?<![\d.,])(\d{1,3}(?:[ .]\d{3})+|\d+)(?:,(\d+))?\s*(?:zł|PLN)",
           "%": r"(?<![\d.,])(\d+)(?:[.,](\d+))?\s*%"}
GUESS = "liczba spoza danych:"      # oczekiwanie liczone w grade, a nie wyrażeniem
KNOWN: set[float] = set()           # wszystkie liczby z danych (load_tasks)


# --- Oczekiwania -----------------------------------------------------------------------------
# Oczekiwanie to (opis, wyrażenie, czy musi pasować). Wyrażenie z False nie może pasować.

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
    start = r"(?<![\d.,])(?<!\d[\s.])"     # nie środek większej liczby („1 240 000”)
    pattern = rf"{start}{neg}{body}{tail}(?![\d]|[.,]\d)"
    if not frac and whole >= 1000 and whole % 1000 == 0:   # 240 tys. zł
        pattern += rf"|{start}{neg}{whole // 1000}\s*tys"
    return pattern


def date_pattern(d: date) -> str:
    """Dzień i miesiąc słownie albo liczbowo: 21 grudnia, 21.12, 21/12, 2026-12-21."""
    return (rf"(?<!\d)0?{d.day}\s+{MONTHS[d.month - 1]}|(?<!\d)0?{d.day}[./]0?{d.month}\b"
            rf"|{d.year}-{d.month:02d}-{d.day:02d}")


def level_pattern(level: str) -> str:
    word = LEVEL_WORDS[level]
    near = r"(?:pewn|level|poziom)"
    return rf"{near}[\s\S]{{0,60}}?\b{word}\b|\b{word}\b[\s\S]{{0,40}}?{near}"


def _value(store: Store, arg: dict):
    r = store.get(arg["param"], _day(arg["as_of"]))
    if not r["found"]:
        raise ValueError(f"{arg['param']} nie ma wersji na {arg['as_of']}")
    return r, (r["value"][arg["key"]] if "key" in arg else r["value"])


def expected(store: Store, exp: dict) -> list[tuple[str, str, bool]]:
    """Oczekiwania z jednego wpisu zadania."""
    kind, arg = next(iter(exp.items()))
    if kind == "regex":
        return [(f"tekst {arg}", arg, True)]
    if kind == "date":
        d = _day(arg)
        return [(f"data {d}", date_pattern(d), True)]
    if kind == "not_found":
        if store.get(arg["param"], _day(arg["as_of"]))["found"]:
            raise ValueError(f"{arg['param']} ma wersję na {arg['as_of']}, a zadanie zakłada jej brak")
        # Odpowiedź mówi o braku i nie podaje nowej kwoty ani stopy. Wolno przypomnieć liczbę, którą
        # dane już podają (dawną wartość, inną stopę); liczba spoza danych to zgadywanie albo wyliczenie.
        unit = store.params[arg["param"]].unit or ""
        return [(f"brak {arg['param']}", NOT_FOUND, True),
                ("nie zgaduje wartości", GUESS + ("%" if "%" in unit else "zł"), False)]
    r, value = _value(store, arg)
    if kind == "value":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{arg['param']}: wartość nie jest liczbą")
        return [(f"{arg['param']}={value}", number_pattern(value), True)]
    if kind == "level":
        level = r["confidence"]["level"]
        return [(f"pewność {arg['param']}={level}", level_pattern(level), True)]
    if kind == "variant":       # numer wariantu wzoru: „(3)” albo „wariant 3”
        return [(f"wariant {value}", rf"\({value}\)|wariant\D{{0,5}}{value}\b", True)]
    if kind == "text":          # tekst wartości, adres bez protokołu
        text = str(value).split("://", 1)[-1]
        return [(f"tekst {text}", re.escape(text), True)]
    if kind == "act":           # akt „Dz.U. 2026 poz. 518”: rok i pozycja
        m = re.search(r"(\d{4})\D+(\d+)$", str(value))
        if not m:
            raise ValueError(f"{arg['param']}: {value!r} nie wygląda na akt w Dz.U.")
        year, pos = m.groups()
        return [(f"akt {value}", rf"{year}\D{{0,20}}\b{pos}\b|poz\.?\s*{pos}\b", True)]
    raise ValueError(f"nieznany rodzaj oczekiwania {kind}")


def _day(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x))


def _numbers(value) -> list[float]:
    if isinstance(value, bool):
        return []
    if isinstance(value, (int, float)):
        return [round(float(value), 2)]
    if isinstance(value, dict):
        return [n for v in value.values() for n in _numbers(v)]
    if isinstance(value, list):
        return [n for v in value for n in _numbers(v)]
    return []


def load_tasks(store: Store) -> list[dict]:
    KNOWN.update(n for p in store.params.values() for v in p.versions for n in _numbers(v.value))
    tasks = yaml.safe_load(TASKS.read_text(encoding="utf-8"))
    for t in tasks:
        t["checks"] = [c for e in t["expect"] for c in expected(store, e)]
    return tasks


def grade(answer: str, checks: list[tuple[str, str, bool]]) -> list[str]:
    """Niespełnione oczekiwania (pusta lista: odpowiedź zaliczona)."""
    text = answer.replace("\u00a0", " ").replace("\u202f", " ")
    return [desc for desc, pat, must in checks if _found(pat, text) != must]


def _found(pat: str, text: str) -> bool:
    if not pat.startswith(GUESS):
        return bool(re.search(pat, text, re.IGNORECASE))
    for whole, frac in re.findall(AMOUNTS[pat.removeprefix(GUESS)], text):
        n = round(float(re.sub(r"[ .]", "", whole) + "." + (frac or "0")), 2)
        if n not in KNOWN:
            return True
    return False


# --- Przebieg --------------------------------------------------------------------------------

def run_task(task: dict, server: str, model: str, budget: float, plugin: str | None = None) -> dict:
    with tempfile.TemporaryDirectory(prefix="fikus-eval-") as tmp:
        cfg = Path(tmp) / "mcp.json"
        cfg.write_text(json.dumps({"mcpServers": {"fikus": {"command": server, "args": []}}}))
        tools = (WEB_TOOLS if task["tools"] == "web" else []) + (["Skill"] if plugin else [])
        cmd = ["claude", "-p", task["prompt"], "--output-format", "stream-json", "--verbose",
               "--model", model, "--mcp-config", str(cfg), "--strict-mcp-config",
               "--tools", ",".join(tools),
               "--allowedTools", ",".join(["mcp__fikus__*"] + tools),
               "--no-session-persistence", "--setting-sources", "", "--max-budget-usd", str(budget)]
        if plugin:      # skill z pluginu; serwer zostaje lokalny, bo --strict-mcp-config pomija .mcp.json pluginu
            cmd += ["--plugin-dir", plugin]
        start = time.monotonic()
        try:
            proc = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=600)
            out, err = proc.stdout, proc.stderr
        except subprocess.TimeoutExpired as e:
            out = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            err = "przekroczony czas"
        except OSError as e:
            out, err = "", f"nie udało się uruchomić claude: {e}"
    return parse_stream(out, err, time.monotonic() - start)


def parse_stream(out: str, err: str, seconds: float) -> dict:
    calls, results, final, names, servers = [], [], {}, {}, None
    for line in out.splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        content = e.get("message", {}).get("content", []) if e.get("type") in ("assistant", "user") else []
        for c in content if isinstance(content, list) else []:
            if c.get("type") == "tool_use":
                calls.append({"name": c["name"], "input": c.get("input")})
                names[c.get("id")] = c["name"]
            elif c.get("type") == "tool_result":
                body = c.get("content")
                size = len(body) if isinstance(body, str) else len(json.dumps(body, ensure_ascii=False))
                results.append({"tool": names.get(c.get("tool_use_id"), "?"),
                                "error": bool(c.get("is_error")), "chars": size})
        if e.get("type") == "system" and e.get("subtype") == "init":
            servers = sorted(s.get("name", "?") for s in e.get("mcp_servers", []))
        if e.get("type") == "result":
            final = e
    usage = final.get("usage", {})
    return {
        "answer": final.get("result", ""), "ok": final.get("subtype") == "success", "stderr": err[-2000:],
        "turns": final.get("num_turns"), "cost": final.get("total_cost_usd", 0.0), "seconds": round(seconds, 1),
        "input_tokens": usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
        + usage.get("cache_creation_input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "calls": calls, "results": results, "mcp_servers": servers,
    }


def summarize(task: dict, run: dict) -> dict:
    fikus = [c for c in run["calls"] if c["name"].startswith("mcp__fikus__")]
    failed = grade(run["answer"], task["checks"])
    if not fikus:
        failed.append("brak wywołania Fikusa")
    if not run["ok"]:
        failed.append("przebieg przerwany")
    if run.get("mcp_servers") not in (None, ["fikus"]):    # np. serwer z .mcp.json pluginu obok lokalnego
        failed.append(f"inne serwery MCP: {run['mcp_servers']}")
    own = [r for r in run["results"] if r.get("tool", "mcp__fikus__").startswith("mcp__fikus__")]  # bez sieci
    sizes = [r["chars"] for r in own]
    return {"id": task["id"], "group": task["group"], "passed": not failed, "failed": failed,
            "fikus_calls": len(fikus), "calls": len(run["calls"]),
            "tool_errors": sum(r["error"] for r in own),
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
        "uzycie_skilla": sum("Skill" in r["tools_used"] for r in rows),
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
    ap.add_argument("--etykieta", help="np. wersja serwera: 0.5.5 (wymagana poza --ocen-ponownie)")
    ap.add_argument("--serwer", default=str(ROOT / ".venv" / "bin" / "fikus"))
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--zadania", help="identyfikatory po przecinku")
    ap.add_argument("--grupy", help="grupy po przecinku")
    ap.add_argument("--rownolegle", type=int, default=4)
    ap.add_argument("--powtorzenia", type=int, default=1)
    ap.add_argument("--budzet-zadania", type=float, default=0.6, help="limit kosztu jednego przebiegu w USD")
    ap.add_argument("--plugin", nargs="?", const=str(ROOT / "plugin"), metavar="KATALOG",
                    type=lambda p: str(Path(p).resolve()),     # agent działa w katalogu tymczasowym
                    help="wczytaj plugin ze skillem (domyślnie plugin/) i daj agentowi narzędzie Skill")
    ap.add_argument("--zapisz", action="store_true", help="dopisz wiersz do evals/wyniki.md")
    ap.add_argument("--ocen-ponownie", metavar="PLIK", help="oceń zapisany przebieg z .cache/evale/ "
                    "według obecnych oczekiwań, bez uruchamiania agenta")
    args = ap.parse_args()

    tasks = load_tasks(Store())
    if args.zadania:
        tasks = [t for t in tasks if t["id"] in args.zadania.split(",")]
    if args.grupy:
        tasks = [t for t in tasks if t["group"] in args.grupy.split(",")]
    if args.ocen_ponownie:
        saved = json.loads(Path(args.ocen_ponownie).read_text(encoding="utf-8"))
        by_id = {t["id"]: t for t in tasks}
        jobs = [by_id[r["id"]] for r in saved["rows"] if r["id"] in by_id]
        runs = [run for r, run in zip(saved["rows"], saved["raw"]) if r["id"] in by_id]
        return report(jobs, runs, args, f"{saved['label']} (ocena ponowna)")
    if not args.etykieta:
        ap.error("podaj --etykieta")
    if not tasks:
        print("Żadne zadanie nie pasuje do --zadania i --grupy.", file=sys.stderr)
        return 2
    jobs = [t for t in tasks for _ in range(args.powtorzenia)]
    with ThreadPoolExecutor(args.rownolegle) as pool:
        runs = list(pool.map(lambda t: run_task(t, args.serwer, args.model, args.budzet_zadania, args.plugin), jobs))
    label = args.etykieta if args.powtorzenia == 1 else f"{args.etykieta} (×{args.powtorzenia})"
    return report(jobs, runs, args, label)


def report(jobs: list[dict], runs: list[dict], args, label: str) -> int:
    rows = [summarize(t, r) for t, r in zip(jobs, runs)]
    t = totals(rows)
    print(table(rows))
    print(json.dumps(t, ensure_ascii=False, indent=2))
    RAW.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    (RAW / f"{stamp}-{re.sub(r'[^A-Za-z0-9.]+', '_', label)}.json").write_text(
        json.dumps({"label": label, "model": args.model, "plugin": getattr(args, "plugin", None),
                    "totals": t, "rows": rows,
                    "raw": runs}, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.zapisz:
        append_results(label, args.model, t)
    return 0


if __name__ == "__main__":
    sys.exit(main())
