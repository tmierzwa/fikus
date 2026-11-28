"""Poziomy szczegółowości odpowiedzi, wyszukiwanie i dzielenie list na strony.

Decyzja z 28 listopada 2026 r.: listy domyślnie zwracają skrót, a odpowiedź przy domyślnym poziomie
mieści się w budżecie znaków. Claude Code wynik dłuższy niż 50 tys. znaków zapisuje do pliku, zamiast
pokazać go modelowi, więc lista dłuższa niż budżet przychodzi stronami.
"""
from __future__ import annotations

import json
import unicodedata
from typing import Callable, Literal

Detail = Literal["index", "summary", "standard", "full"]
DETAILS: tuple[str, ...] = ("index", "summary", "standard", "full")
PAGE_BUDGET = 39_500        # znaki tekstu pozycji jednej strony listy (z nagłówkiem do 40 tys.), tak jak widzi go model
VALUE_LIMIT = 1_000         # dłuższa wartość nie trafia do skrótu
_SOURCE_BRIEF = ("kind", "title", "url", "article", "as_of")


def size(obj) -> int:
    return len(json.dumps(obj, ensure_ascii=False, default=str))


def shape(full: dict, detail: str, kind: str) -> dict:
    """Wynik Store.get przycięty do poziomu. Poziom index buduje Store.index_entry."""
    if detail == "full" or not full["found"]:
        return full
    if detail == "standard":
        out = {k: v for k, v in full.items() if k != "verification"}
        out["sources"] = [{k: s[k] for k in _SOURCE_BRIEF if k in s} for s in full["sources"]]
        return out
    conf = full["confidence"]
    out = {k: full[k] for k in ("id", "found", "name", "unit", "valid_from", "valid_to", "see_also")}
    out["kind"] = kind
    value = full["value"]
    if kind == "rule":
        out["value"] = None
        out["steps_count"] = len(value["steps"])
    elif size(value) > VALUE_LIMIT:
        out["value"] = None
        out["value_truncated"] = True
    else:
        out["value"] = value
    out["confidence"] = {"level": conf["level"], "has_open_issue": conf.get("open_issue") is not None,
                         "open_issue_scope": conf.get("open_issue_scope"),
                         "unconfirmed_fields": conf.get("unconfirmed_fields")}
    out["has_not_covered"] = full["not_covered"] is not None
    return out


def fold(text: str) -> str:
    """Małe litery bez polskich znaków i separatorów: „Składka_zdrowotna” → „skladka zdrowotna”."""
    text = text.casefold().replace("ł", "l")
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in text).split())


def matches_query(query: str, *texts: str) -> bool:
    """Każde słowo zapytania (bez końcówki odmiany) występuje w identyfikatorze albo nazwie."""
    hay = fold(" ".join(texts))
    for word in fold(query).split():
        stem = word if len(word) <= 4 else word[:max(4, len(word) - 2)]
        if stem not in hay:
            return False
    return True


def paginate(items: list, cursor: str | None, budget: int = PAGE_BUDGET,
             measure: Callable[[object], int] = size) -> tuple[list, str | None]:
    """Kolejne pozycje od kursora, póki mieszczą się w budżecie (zawsze co najmniej jedna)."""
    start = 0
    if cursor is not None:
        if not cursor.isdigit() or int(cursor) > len(items):
            raise ValueError(f"nieprawidłowy kursor {cursor!r}; użyj wartości next_cursor z poprzedniej strony")
        start = int(cursor)
    page, used = [], 2
    for item in items[start:]:
        n = measure(item) + 1
        if page and used + n > budget:
            break
        page.append(item)
        used += n
    end = start + len(page)
    return page, (str(end) if end < len(items) else None)
