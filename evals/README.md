# Evale: czy Fikus pomaga agentom

Zadania w [`zadania.yaml`](zadania.yaml) to pytania, jakie użytkownik zadaje agentowi o rozliczanie JDG,
bez wzmianki o Fikusie. [`uruchom.py`](uruchom.py) zadaje każde z nich agentowi Claude Code (`claude -p`)
z serwerem Fikusa i sprawdza odpowiedź automatycznie. Mierzy też, ile razy agent wywołał Fikusa, ile
znaków zwróciły narzędzia, ile było błędów i ile kosztował przebieg. Dzięki temu widać, czy zmiana
w narzędziach skraca agentowi drogę do poprawnej odpowiedzi.

Grupy zadań:

- `wartosc`: jedna wartość na dany dzień;
- `okres`: wartości z kilku lat albo z okresu, w którym się zmieniały;
- `terminy`: termin z przesunięciem na dzień roboczy (datę liczy agent);
- `pewnosc`: czy agent podaje poziom pewności;
- `schemat`: wersja schematu albo wzoru formularza;
- `brak`: dane nie mają wartości na ten dzień, a agent ma to powiedzieć zamiast zgadywać;
- `wybor`: agent ma też wyszukiwanie w sieci, a zadanie sprawdza, czy sięgnie po Fikusa.

Odpowiedź zalicza się, gdy spełnia wszystkie oczekiwania i agent wywołał co najmniej jedno narzędzie
Fikusa. Wartości oczekiwane skrypt czyta z danych, więc zadania nie powtarzają liczb. Wyjątek to daty
terminów: serwer ich nie liczy, więc są wpisane w zadaniach. Zadanie o brakującej wartości zalicza
odpowiedź, która mówi o braku i nie podaje nowej kwoty.

## Uruchomienie

Przebieg kosztuje (około 2 USD za wszystkie zadania na modelu Sonnet), więc uruchamia się go tylko
za zgodą opiekuna, w ustalonym budżecie. Nie działa w CI.

```bash
python evals/uruchom.py --etykieta "opis zmiany"            # wszystkie zadania
python evals/uruchom.py --etykieta test --grupy wybor       # jedna grupa
python evals/uruchom.py --etykieta "0.6.0" --zapisz         # z wierszem w wyniki.md
```

`--plugin` wczytuje plugin z `plugin/` (skill `parametry-jdg`) i daje agentowi narzędzie Skill; serwer zostaje ten z `--serwer`. Porównanie z przebiegiem bez `--plugin` pokazuje, co zmienia skill.

`--serwer` wskazuje polecenie serwera (domyślnie `.venv/bin/fikus`), więc można porównać dwie wersje.
Każde zadanie działa w pustym katalogu tymczasowym, bez ustawień projektu i użytkownika. Surowe
przebiegi trafiają do `.cache/evale/`.

## Zasady dla zadań

- Bez danych podatnika: pytania ogólne i profile przykładowe, bez kwot z deklaracji, NIP ani PESEL.
- Bez wzmianki o Fikusie w pytaniu.
- Każde oczekiwanie da się sprawdzić automatycznie; `tests/test_evale.py` sprawdza, że oczekiwania
  pasują do danych.
