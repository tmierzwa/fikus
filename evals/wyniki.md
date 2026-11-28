# Wyniki evali

Każdy wiersz to jeden przebieg `python evals/uruchom.py --zapisz`. Znaki to łączna długość wyników
narzędzi w jednym zadaniu (średnio), a największy wynik to najdłuższa pojedyncza odpowiedź narzędzia.
Koszt to suma dla całego przebiegu według Claude Code.

| Data | Etykieta | Model | Zaliczone | Grupy | Wywołania Fikusa (średnio) | Błędy narzędzi | Znaki wyników (średnio) | Największy wynik | Tokeny wejścia (średnio) | Koszt USD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-28 | 0.5.5 (przed refaktoryzacją) | sonnet | 31/31 | brak 2/2, pewnosc 4/4, schemat 3/3, terminy 5/5, wartosc 12/12, wybor 5/5 | 2.97 | 21 | 10780 | 16626 | 48202 | 2.15 |
