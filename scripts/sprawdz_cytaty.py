"""Sprawdza, że każdy cytat przy źródle jest dosłownie w oficjalnym tekście tego źródła.

Użycie: python scripts/sprawdz_cytaty.py [--offline]
--offline: tylko teksty już zapisane w pamięci podręcznej (bez pobierania).
Najpierw pobiera równolegle teksty, których brakuje w pamięci podręcznej (najwyżej dwa połączenia
z jednym serwerem). Zapisany tekst, w którym brakuje któregoś cytatu, pobiera raz od nowa, bo strona
mogła się zmienić po zapisaniu; cytat musi być w nowym tekście. Potem sprawdza cytaty po kolei, więc komunikaty mają zawsze tę samą kolejność.
Kończy się kodem 1, jeśli któryś cytat nie zgadza się z tekstem, tekstu nie da się pobrać
albo któraś wersja nie ma sprawdzonego cytatu ze źródła pierwotnego. W trybie --offline
brak tekstu w pamięci nie jest błędem, ale jest liczony osobno.
W GitHub Actions zapisuje wynik kroku „komplet”: true, gdy udało się pobrać teksty wszystkich źródeł
(także wtedy, gdy któryś cytat się nie zgadza). Na main tylko taki komplet trafia do pamięci dla PR-ów.
"""
import os
import sys

from fikus.cytaty import cached_text, fetch_text, prefetch, quote_in, text_url
from fikus.store import Store


def main() -> int:
    offline = "--offline" in sys.argv
    bad = missing = ok = absent = unfetched = 0
    params = list(Store().params.values())
    errors: dict[str, Exception] = {}
    if not offline:
        urls = [text_url(s.url) for p in params for v in p.versions for s in v.sources if s.quote]
        texts = {u: cached_text(u) for u in dict.fromkeys(urls)}
        stale = {text_url(s.url) for p in params for v in p.versions for s in v.sources
                 if s.quote and (t := texts[text_url(s.url)]) is not None and not quote_in(s.quote, t)}
        errors = prefetch((u for u, t in texts.items() if t is None or u in stale),
                          fetch=lambda u: fetch_text(u, refresh=u in stale))
    for p in params:
        for v in p.versions:
            primary_quoted = False
            for s in v.sources:
                if not s.quote:
                    continue
                try:
                    if (err := errors.get(text_url(s.url))) is not None:
                        raise err
                    text = cached_text(s.url) if offline else fetch_text(s.url)
                except Exception as e:      # noqa: BLE001
                    print(f"BŁĄD   {p.id} {v.valid_from}: nie da się pobrać {s.url}: {e}")
                    bad += 1
                    unfetched += 1
                    continue
                if text is None:
                    print(f"BRAK   {p.id} {v.valid_from}: brak tekstu w pamięci dla {s.url}")
                    absent += 1
                    primary_quoted |= s.kind == "primary"   # nie da się sprawdzić offline
                    continue
                if quote_in(s.quote, text):
                    ok += 1
                    primary_quoted |= s.kind == "primary"
                else:
                    print(f"ŹLE    {p.id} {v.valid_from}: cytatu nie ma w {s.url}")
                    bad += 1
            if not primary_quoted:
                missing += 1
                print(f"BEZ    {p.id} {v.valid_from}: brak sprawdzonego cytatu ze źródła pierwotnego")
    print(f"\nzgodne cytaty: {ok}, niezgodne: {bad}, wersje bez cytatu pierwotnego: {missing}"
          + (f", niesprawdzone offline: {absent}" if absent else ""))
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"komplet={'false' if unfetched or absent else 'true'}\n")
    return 1 if bad or missing else 0


if __name__ == "__main__":
    sys.exit(main())
