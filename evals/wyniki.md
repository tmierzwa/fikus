# Wyniki evali

Każdy wiersz to jeden przebieg `python evals/uruchom.py --zapisz`. Znaki to łączna długość wyników
narzędzi w jednym zadaniu (średnio), a największy wynik to najdłuższa pojedyncza odpowiedź narzędzia.
Koszt to suma dla całego przebiegu według Claude Code.

| Data | Etykieta | Model | Zaliczone | Grupy | Wywołania Fikusa (średnio) | Błędy narzędzi | Znaki wyników (średnio) | Największy wynik | Tokeny wejścia (średnio) | Koszt USD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-28 | 0.5.5 (przed refaktoryzacją) | sonnet | 31/31 | brak 2/2, pewnosc 4/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 2.97 | 21 | 10780 | 16626 | 48202 | 2.15 |
| 2026-11-28 | PR 1: poziomy i wyszukiwanie | sonnet | 31/31 | brak 2/2, pewnosc 4/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 2.29 | 0 | 6654 | 15641 | 47331 | 2.02 |
| 2026-11-28 | PR 1 po przeglądzie | sonnet | 31/31 | brak 2/2, pewnosc 4/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 1.97 | 0 | 7452 | 15641 | 45819 | 2.04 |
| 2026-11-28 | PR 2: pola profilu | sonnet | 31/31 | brak 2/2, pewnosc 4/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 1.71 | 0 | 8465 | 30758 | 48403 | 2.18 |
| 2026-11-28 | PR 3: historia i rok | sonnet | 31/31 | brak 2/2, pewnosc 4/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 1.68 | 1 | 6548 | 15641 | 48826 | 2.01 |
| 2026-11-28 | PR 4: ze skillem | sonnet | 31/32 | brak 1/2, okres 1/1, pewnosc 4/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 2.12 | 0 | 7413 | 15641 | 90455 | 3.16 |
| 2026-11-28 | poprawki przed 0.6.1 | sonnet | 31/32 | brak 2/2, okres 1/1, pewnosc 4/4, schemat 3/3, terminy 4/5, wartosc 12/12, wybor 5/5 | 1.53 | 0 | 7219 | 28282 | 46718 | 2.09 |
| 2026-11-28 | poprawki przed 0.6.1 po przeglądzie | sonnet | 32/32 | brak 2/2, okres 1/1, pewnosc 4/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 1.66 | 1 | 7399 | 29750 | 48277 | 2.19 |
| 2026-11-28 | 0.6.1 | sonnet | 32/32 | brak 2/2, okres 1/1, pewnosc 4/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 1.66 | 0 | 7333 | 28282 | 50069 | 2.16 |
| 2026-12-07 | przed PR 189 (main dcdb156) | sonnet | 31/32 | brak 2/2, okres 1/1, pewnosc 3/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 2.19 | 0 | 9749 | 17181 | 38319 | 1.79 |
| 2026-12-07 | PR 189: cytaty na żądanie | sonnet | 32/32 | brak 2/2, okres 1/1, pewnosc 4/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 1.97 | 0 | 8196 | 16695 | 38954 | 1.69 |
| 2026-12-07 | PR 189: węższe zdanie o cytatach | sonnet | 32/32 | brak 2/2, okres 1/1, pewnosc 4/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 1.94 | 0 | 8544 | 28265 | 41642 | 1.77 |
