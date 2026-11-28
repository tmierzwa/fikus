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
    if detail == "full" or (not full["found"] and detail == "standard"):
        return full
    if not full["found"]:
        return full | {"kind": kind}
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


# Słowa, które nic nie mówią o parametrze („limit dla ryczałtu”, „kiedy zapłacić ZUS”).
STOP_WORDS = {"dla", "do", "od", "na", "w", "we", "z", "ze", "za", "przy", "po", "o", "i", "a", "oraz", "lub",
              "albo", "czy", "jak", "jaki", "jaka", "jakie", "kiedy", "ile", "jest", "sa", "to", "mam", "moj",
              "moja", "moje", "wysokosc", "kwota", "ilosc", "the", "of", "for"}


def _stem(word: str) -> str:
    """Rdzeń bez końcówki odmiany: „ryczałtowy” → „ryczalt”, „składki” → „skla”."""
    return word if len(word) <= 4 else word[:max(4, len(word) - 3)]


def _words(query: str) -> list[str]:
    return [w for w in fold(query).split() if len(w) > 1 and w not in STOP_WORDS]


def query_score(query: str, *texts: str) -> tuple[int, int]:
    """Ile słów zapytania występuje na początku słów identyfikatora albo nazwy, na ile słów."""
    hay = fold(" ".join(texts)).split()
    words = _words(query)
    return sum(any(h.startswith(_stem(w)) for h in hay) for w in words), len(words)


def matches_query(query: str, *texts: str) -> bool:
    """Pasuje co najmniej połowa słów zapytania: agent często dopisuje słowa, których nazwa nie ma."""
    hit, total = query_score(query, *texts)
    return hit > 0 and 2 * hit >= total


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
