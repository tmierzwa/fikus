# Jak liczy się pewność

Opis dla kontrybutorów: jak dowody zapisane przy wersji parametru dają poziom pewności. Użytkownik serwera
potrzebuje tylko poziomów i dowodów z [README](../README.md#pewność-danych).

## Poziomy

| Poziom | Kiedy |
| --- | --- |
| `wysoka` | cytat ze źródła pierwotnego i co najmniej dwa inne dowody, bez otwartego pytania |
| `średnia` | ten sam komplet dowodów, ale otwarte pytanie dotyczy tylko przypadku brzegowego (`open_issue_scope: edge_case`) |
| `niska` | mniej dowodów albo otwarte pytanie o samą wartość lub rdzeń zasady (`open_issue_scope: value`) |

Otwarte pytanie bez podanego zakresu liczy się jak pytanie o samą wartość.

## Dowody

| Dowód | Kiedy jest |
| --- | --- |
| `cytat` | wersja ma źródło pierwotne z dosłownym cytatem, sprawdzanym skryptem w oficjalnym tekście |
| `drugie_zrodlo` | niezależne (`independent: true`) albo kontrolne (`kind: control`) źródło z własnym cytatem, które samo podaje tę samą wartość i jest innym dokumentem (adresem) niż źródło pierwotne z cytatem; źródła, które dają wartość dopiero razem, nie są niezależne |
| `agent` | data raportu subagenta `weryfikator-zrodel` bez niezgodności (`agent_check`) |
| `deklaracje` | zgodność z deklaracją przyjętą przez urząd, zgłoszona przez kontrybutora bez danych podatnika (`filed_documents`) |
| `ekspert` | odpowiedź eksperta przekazana przez opiekuna, z datą i podstawą (`expert`) |

## Potwierdzanie po kawałku

- Zasadę obliczeń i wartość złożoną z kilku pól (na przykład schemat JPK) można potwierdzać po kawałku. Źródło wymienia w `confirms` kroki (`step_1`, `step_2`, …) albo pola (klucze wartości i `period` dla okresu), które samo podaje, i musi mieć cytat. Dowód `drugie_zrodlo` jest spełniony, gdy każdy krok albo pole podają co najmniej dwa różne dokumenty z cytatem, w tym źródło pierwotne; jeden dokument liczy się raz. Kroki i pola bez drugiego dokumentu są w `confidence.unconfirmed_fields`, a otwarte pytanie nadal obniża pewność.
  - Wartość złożona z kilku pól (na przykład tabela stawek albo kwot) zawsze potwierdza pola przez `confirms`; bez nich ma wszystkie pola i okres w `unconfirmed_fields`. Nie dotyczy to terminu (dzień i miesiąc), który jest jedną wartością.
  - Bez `confirms` zasadę potwierdza jeden dokument, który sam podaje wszystkie jej kroki. Gdy któreś źródło wersji używa `confirms`, liczy się tylko potwierdzenie po kawałku, a źródło kontrolne bez `confirms` go nie zastępuje.
  - Okresu zasady nie potwierdza się osobno, bo wiele wersji zaczyna się na początku zakresu danych; opisuje go notatka.
  - Dane zaczynają się 1 stycznia 2024 r. (data odcięcia). Wersja, która zaczyna się tego dnia, ma umowny początek, którego nie potwierdza się dokumentami; notatka wersji to mówi. Przy takiej wersji `period` w `confirms` dotyczy tylko jej końca, a wersja bez końca ma okres potwierdzony.
  - Adres pliku schematu (`xsd_url`) potwierdza też sam plik spod tego adresu, jeśli cytat z pliku podaje kod systemowy formularza. Skrypt cytatów dopisuje na końcu tekstu źródła wartości atrybutów z plików XML i XSD oraz adresy linków ze stron, więc je też można cytować.
  - Przy schemacie z CRWDE plik schematu, którego adres podają już dwa dokumenty, sam potwierdza kod systemowy i wersję schematu, gdy wymienia je w `confirms`, a wyróżnik wzoru o tym samym numerze sam potwierdza okres. Koniec okresu zamkniętej wersji wynika z potwierdzonego początku następnej wersji, która zaczyna się dzień później.

Pełne zasady pracy z danymi są w [CLAUDE.md](../CLAUDE.md) i [CONTRIBUTING.md](../CONTRIBUTING.md).
