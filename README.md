<h1 align="center">
  <img src="docs/fikus-logo.png" width="200" alt="Fikus">
</h1>

<p align="center">
  Serwer MCP dla przepisów dotyczących JDG w Polsce, ze źródłami.
</p>

<p align="center">
  <a href="https://pypi.org/project/fikus/"><img src="https://img.shields.io/pypi/v/fikus" alt="PyPI"></a>
  <a href="https://github.com/tmierzwa/fikus/actions/workflows/testy.yml"><img src="https://github.com/tmierzwa/fikus/actions/workflows/testy.yml/badge.svg" alt="testy"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/kod-Apache%202.0-blue" alt="Kod: Apache 2.0"></a>
  <a href="data/LICENSE"><img src="https://img.shields.io/badge/dane-CC%20BY%204.0-green" alt="Dane: CC BY 4.0"></a>
</p>

Fikus podaje stawki, progi, terminy i dni wolne potrzebne do rozliczenia jednoosobowej działalności gospodarczej. Każda wartość ma okres obowiązywania, źródło pierwotne z dosłownym cytatem i poziom pewności. 

Serwer niczego nie liczy: zasady obliczeń opisuje krokami z podstawą prawną, a liczy klient, na przykład aplikacja księgowa albo agent AI.

> [!WARNING]
> Fikus nie jest doradztwem podatkowym ani prawnym. Dane mogą być błędne, niepełne albo nieaktualne i są udostępnione „tak jak są”, bez gwarancji. Przed złożeniem deklaracji lub zapłatą sprawdź wartość w podanym źródle, zwłaszcza gdy pewność jest `niska` albo `średnia`.
>
> *Fikus is not tax or legal advice. The data may be wrong or out of date and is provided as is, without warranty. Always check the cited source.*

## Szybki start

Potrzebny jest [uv](https://docs.astral.sh/uv/).

Claude Code, plugin z serwerem i skillem `parametry-jdg`, który mówi agentowi, jak korzystać z narzędzi:

```bash
claude plugin marketplace add tmierzwa/fikus
```

```bash
claude plugin install fikus@fikus
```

Claude Code, sam serwer (zamiast pluginu, nie razem z nim: dwa serwery dawałyby agentowi te same narzędzia dwa razy):

```bash
claude mcp add fikus -- uvx fikus@latest
```

Claude Desktop: pobierz plik `fikus-X.Y.Z.mcpb` z [ostatniego wydania](https://github.com/tmierzwa/fikus/releases/latest) i otwórz go dwuklikiem: Claude Desktop zaproponuje instalację. Pythona i zależności instaluje sam Claude Desktop przy pierwszym uruchomieniu. Paczka ma dane z jednej wersji, więc po nowym wydaniu trzeba zainstalować nowy plik.

Inny klient MCP (Cursor i inne) albo Claude Desktop bez paczki:

```json
{
  "mcpServers": {
    "fikus": {
      "command": "uvx",
      "args": ["fikus@latest"]
    }
  }
}
```

Dane są częścią paczki, więc nowe wartości przychodzą z nowymi wersjami. `fikus@latest` sprawdza przy każdym starcie, czy na PyPI jest nowsza wersja. Bez `@latest` uv może uruchamiać wersję z pamięci podręcznej. Bez uv: `pip install fikus` i polecenie `fikus`.

Serwer działa lokalnie przez stdio, tylko czyta dołączone dane i nie łączy się z siecią. Z siecią łączy się tylko uv, gdy przy starcie sprawdza i pobiera nową wersję. Żeby aktualizować świadomie, przypnij wersję (`uvx fikus@X.Y.Z`) i zmieniaj ją po przeczytaniu [CHANGELOG.md](CHANGELOG.md). Serwer jest też w [MCP Registry](https://registry.modelcontextprotocol.io) jako `io.github.tmierzwa/fikus`.

## Narzędzia

| Narzędzie | Co zwraca |
| --- | --- |
| `get_parameter(id, as_of, detail)` | wartość albo zasadę obowiązującą danego dnia, ze źródłami i pewnością; `detail="standard"` bez cytatów i dowodów |
| `get_history(id, start, end, detail, cursor)` | wszystkie wersje parametru, które obowiązują choćby jeden dzień w okresie (np. w roku rozliczenia), od najstarszej; domyślnie skrót: wartość, okres i pewność każdej wersji; bez wersji w okresie wynik ma powód w `reason` |
| `list_profiles()` | profile przykładowe i pola profilu (`tax_form`, `vat`, `zus`, `zaliczki`) z dozwolonymi wartościami; `covered: false` przy wartości, dla której dane nie mają osobnych parametrów |
| `list_parameters(query, profile albo pola profilu, ids, kind, as_of, detail, cursor)` | wyszukiwanie parametrów: `query` szuka słów w identyfikatorach i nazwach (bez względu na wielkość liter, polskie znaki i końcówki; najlepiej dopasowane najpierw), `profile` zostawia parametry, które dotyczą profilu (te bez ograniczeń i te, których forma opodatkowania, rozliczenie VAT, rodzaj ZUS i sposób wpłacania zaliczek pasują do profilu), `ids` wybiera konkretne, `kind` rodzaj. Domyślnie skrót: wartość, okres i pewność |
| `deadlines(year, month, profile albo pola profilu)` | reguły terminów przypadających w miesiącu (bez `month`: w całym roku, każda reguła raz z listą miesięcy `months`), dni wolne i zasadę przesunięcia (z późniejszymi wersjami z tego okresu w `shift_rule_changes`); datę liczy klient. Terminy są dobrane do profilu tak jak w `list_parameters`: termin JPK według rozliczenia VAT, a termin zaliczki według sposobu wpłacania zaliczek (miesięczne albo kwartalne). Źródła terminów są bez cytatów (pełne daje `get_parameter`). Bez profilu: wszystkie terminy |
| `get_schema(form, as_of)` | wersję schematu XSD deklaracji z adresem pliku (`xsd_url`) albo wzór formularza; symbole są pod tabelą |
| `changes(since, ids, profile albo pola profilu, detail, cursor)` | wersje parametrów sprawdzone od podanej daty; liczy się data sprawdzenia, a nie data wejścia przepisu w życie. Domyślnie bez wartości |

- Daty mają format `RRRR-MM-DD`. Bez `as_of` obowiązuje dzisiejsza data w Polsce.
- Profil podajesz identyfikatorem profilu przykładowego (`profile`) albo polami `tax_form`, `vat`, `zus` i `zaliczki`, także tylko częścią z nich. Przy profilu częściowym brakujące pole niczego nie wyklucza, a wynik ma `profile_partial: true` i w `unresolved_fields` pola, od których zależy część wyniku (terminy z `deadlines` mają też `applies_to`). Przykładu używaj tylko wtedy, gdy wszystkie jego pola pasują. Gdy dane nie mają osobnych parametrów dla podanej wartości (dziś: VAT zwolniony), wynik ma `scope_warning`. Pola to kategorie z przepisów, a nie dane podatnika.
- Listy mają poziomy szczegółowości (`detail`): `index` (spis bez wartości, z powiązaniami: `related` to parametry używane w krokach zasady i odsyłacze, `used_by` to zasady, które używają parametru w krokach), `summary` (domyślny: wartość, okres i pewność, bez źródeł i kroków zasad), `standard` (także kroki, notatki i źródła bez cytatów) i `full` (wszystko). Strona listy ma do 40 tys. znaków; dalszą część wskazuje `next_cursor`, który podajesz jako `cursor`.
- Wyniki są w `structuredContent` zgodnie z `outputSchema` narzędzia. Wszystkie narzędzia mają `readOnlyHint`.
- Błędny argument daje błąd narzędzia. Przy nieznanym parametrze komunikat podaje do pięciu najbliższych identyfikatorów i wskazuje wyszukiwanie, przy nieznanym profilu wymienia profile, przy profilu podanym razem z polami profilu prosi o jedno z nich, przy złej wartości pola wymienia dozwolone wartości, a przy złej dacie albo miesiącu spoza zakresu od 1 do 12 mówi, co poprawić. Brak wersji na dany dzień nie jest błędem: wynik ma `found: false` i powód w `reason`. Tak samo `get_schema` odpowiada na symbol formularza, którego nie ma w danych.
- Pola `quote`, `note` i opisy kroków to dane z repozytorium. Klient nie powinien ich traktować jak poleceń dla modelu.
- `get_schema` zna schematy JPK_V7M, JPK_V7K, JPK_PKPIR, JPK_EWP, PIT-36, PIT-36L i PIT-28, schemat KEDU dokumentów ubezpieczeniowych ZUS i wzór formularza ZUS_DRA (bez schematu XSD). Przyjmuje symbol z łącznikiem albo podkreśleniem, wielkimi albo małymi literami (PIT-36L, pit_36l). Dla JPK_V7M i JPK_V7K dniem jest pierwszy dzień okresu rozliczeniowego, dla zeznań PIT pierwszy dzień roku podatkowego, a dla ZUS_DRA dzień złożenia dokumentu. Dla JPK_PKPIR, JPK_EWP i KEDU to, od kiedy stosuje się wersję, opisuje notatka wersji.
- `xsd_url` w `get_schema` to adres, pod którym urząd udostępnia plik XSD. Dla JPK_V7M, JPK_V7K i zeznań PIT to adres schematu w Centralnym Repozytorium Wzorów Dokumentów Elektronicznych, a dla JPK_PKPIR i JPK_EWP adres pliku na gov.pl. Nie jest to przestrzeń nazw schematu i może się zmienić bez nowej wersji struktury.

Odpowiedź `get_parameter("zdrowotna.minimum")` w skrócie:

```jsonc
{
  "id": "zdrowotna.minimum",
  "found": true,
  "value": "…", "unit": "PLN/miesiąc",
  "valid_from": "2026-02-01", "valid_to": "2027-01-31",
  "sources": [
    { "kind": "primary", "title": "Komunikat ZUS …", "url": "https://www.zus.pl/…", "quote": "…" },
    { "kind": "control", "title": "…", "url": "https://www.biznes.gov.pl/…", "quote": "…" }
  ],
  "confidence": { "level": "wysoka", "evidence": ["cytat", "drugie_zrodlo", "agent"], "open_issue": null, "open_issue_scope": null, "unconfirmed_fields": null }
}
```

## Pewność danych

Pole `confidence.level` wynika z dowodów zapisanych przy wersji parametru:

| Dowód | Znaczenie |
| --- | --- |
| `cytat` | dosłowny fragment źródła pierwotnego (ISAP/ELI, M.P., komunikat ZUS lub MF), sprawdzany skryptem w oficjalnym tekście |
| `drugie_zrodlo` | niezależne albo kontrolne źródło z własnym cytatem, które samo podaje tę samą wartość i jest innym dokumentem niż źródło pierwotne z cytatem |
| `agent` | sprawdzenie przez osobnego agenta, który porównał wpis ze źródłami |
| `deklaracje` | zgodność z deklaracją przyjętą przez urząd |
| `ekspert` | odpowiedź doradcy podatkowego lub księgowej |

| Poziom | Kiedy |
| --- | --- |
| `wysoka` | cytat i co najmniej dwa inne dowody, bez otwartego pytania |
| `średnia` | ten sam komplet dowodów, ale otwarte pytanie dotyczy tylko przypadku brzegowego (`open_issue_scope: edge_case`) |
| `niska` | mniej dowodów albo otwarte pytanie o samą wartość lub rdzeń zasady (`open_issue_scope: value`) |

- Pewność `średnia` znaczy, że otwarte pytanie (`confidence.open_issue`) dotyczy tylko przypadku brzegowego. Jeśli ten przypadek Cię nie dotyczy, wartość ma pełny komplet dowodów. Otwarte pytanie bez podanego zakresu liczy się jak pytanie o samą wartość.
- Pole `not_covered` mówi, czego wartość nie rozstrzyga, na przykład od jakiej podstawy liczy się limit. Pewność dotyczy wtedy tylko samej wartości. Resztę opisują parametry z `see_also`, każdy z własną pewnością; sprawdź je, zanim użyjesz wartości.
- Przy zasadzie obliczeń `not_covered` wylicza sprawy, których zasada nie opisuje (na przykład deklaracji korygujących). Pewność zasady ich nie obejmuje; jeśli Cię dotyczą, zasada Ci nie wystarczy. Niepuste `see_also` wskazuje parametry, które te sprawy opisują.
- Zasadę obliczeń i wartość złożoną z kilku pól (na przykład schemat JPK) można potwierdzać po kawałku. Źródło wymienia w `confirms` kroki (`step_1`, `step_2`, …) albo pola (klucze wartości i `period` dla okresu), które samo podaje, i musi mieć cytat. Dowód `drugie_zrodlo` jest spełniony, gdy każdy krok albo pole podają co najmniej dwa różne dokumenty z cytatem, w tym źródło pierwotne; jeden dokument liczy się raz. Kroki i pola bez drugiego dokumentu są w `confidence.unconfirmed_fields`, a otwarte pytanie nadal obniża pewność.
  - Wartość złożona z kilku pól (na przykład tabela stawek albo kwot) zawsze potwierdza pola przez `confirms`; bez nich ma wszystkie pola i okres w `unconfirmed_fields`. Nie dotyczy to terminu (dzień i miesiąc), który jest jedną wartością.
  - Bez `confirms` zasadę potwierdza jeden dokument, który sam podaje wszystkie jej kroki. Gdy któreś źródło wersji używa `confirms`, liczy się tylko potwierdzenie po kawałku, a źródło kontrolne bez `confirms` go nie zastępuje.
  - Okresu zasady nie potwierdza się osobno, bo wiele wersji zaczyna się na początku zakresu danych; opisuje go notatka.
  - Dane zaczynają się 1 stycznia 2024 r. (data odcięcia). Wersja, która zaczyna się tego dnia, ma umowny początek, którego nie potwierdza się dokumentami; notatka wersji to mówi. Przy takiej wersji `period` w `confirms` dotyczy tylko jej końca, a wersja bez końca ma okres potwierdzony.
  - Adres pliku schematu (`xsd_url`) potwierdza też sam plik spod tego adresu, jeśli cytat z pliku podaje kod systemowy formularza. Skrypt cytatów dopisuje na końcu tekstu źródła wartości atrybutów z plików XML i XSD oraz adresy linków ze stron, więc je też można cytować.
  - Przy schemacie z CRWDE plik schematu, którego adres podają już dwa dokumenty, sam potwierdza kod systemowy i wersję schematu, gdy wymienia je w `confirms`, a wyróżnik wzoru o tym samym numerze sam potwierdza okres. Koniec okresu zamkniętej wersji wynika z potwierdzonego początku następnej wersji, która zaczyna się dzień później.

## Zakres

Dane obejmują trzy formy opodatkowania: ryczałt od przychodów ewidencjonowanych, podatek liniowy i skalę podatkową.

Dostępne parametry:

- forma opodatkowania:
  - limit przychodów uprawniający do ryczałtu, wyłączenia z ryczałtu i z podatku liniowego;
  - wybór formy opodatkowania: termin i sposób złożenia oświadczenia, kontynuacja i rezygnacja;
- podatek dochodowy:
  - stawki ryczałtu i dosłowny zakres usług informatycznych i inżynierskich według PKWiU (bez przypisania stawki do przychodu);
  - stawka podatku liniowego i limit odliczenia składki zdrowotnej;
  - progi i stawki skali podatkowej;
  - zasady ustalenia podatku i zaliczek miesięcznych dla każdej z trzech form;
  - zaliczki kwartalne i uproszczone, kwartalne opłacanie ryczałtu i limity w euro, od których zależą;
  - zaliczki i ryczałt w okresie zawieszenia działalności;
  - data uzyskania przychodu i przeliczenie przychodu w walucie obcej;
  - ulgi i odliczenia dla każdej z trzech form, z limitami (internet, dzieci, termomodernizacja, darowizny,
    ulga rehabilitacyjna, IKZE);
  - IP Box (stawka i zasada) i ulga badawczo-rozwojowa (procent odliczenia i zasada);
  - wspólne opodatkowanie małżonków i opodatkowanie osoby samotnie wychowującej dzieci, z wyłączeniami;
- koszty na skali i podatku liniowym:
  - limity wydatków na samochody osobowe;
  - próg środka niskocennego, jednorazowa amortyzacja i zasady amortyzacji (bez tabeli stawek);
  - wyłączenie z kosztów płatności poza rachunkiem płatniczym;
- ewidencja i zeznania:
  - zasady ewidencji przychodów na ryczałcie i termin wpisu;
  - schematy zeznań PIT-36, PIT-36L i PIT-28;
  - dane autoryzujące do podpisu deklaracji, zeznań i plików JPK;
- VAT:
  - stawka podstawowa i obniżone, limit zwolnienia podmiotowego, zasada odliczenia;
  - obowiązek wystawiania faktur w KSeF;
  - limit zwolnienia z kasy rejestrującej;
- terminy:
  - zaliczek miesięcznych i kwartalnych oraz zeznań rocznych;
  - JPK_V7M i JPK_V7K;
  - wpisu do ewidencji przychodów;
  - składek ZUS i rocznego rozliczenia składki zdrowotnej;
  - zasada przesunięcia terminu;
  - dni wolne na 2026 i 2027 rok;
- JPK:
  - schematy JPK_V7M, JPK_V7K, JPK_PKPIR i JPK_EWP (narzędzie `get_schema`);
  - zasady przesyłania księgi i ewidencji na ryczałcie w formie JPK;
- składki społeczne:
  - stopy składek, Fundusz Pracy i Fundusz Solidarnościowy;
  - podstawa pełna i preferencyjna, limit rocznej podstawy;
  - ulga na start i Mały ZUS Plus;
  - minimalne i prognozowane przeciętne wynagrodzenie;
  - obowiązek składania deklaracji ZUS DRA, wzór formularza DRA i schemat elektroniczny KEDU;
  - kody terminu przesyłania i tytułu ubezpieczenia oraz zasady wypełniania bloków DRA o finansowaniu składek
    i składce zdrowotnej;
- składka zdrowotna:
  - progi i kwoty na ryczałcie;
  - stopy i zasady obliczenia na podatku liniowym i skali, z rozliczeniem rocznym;
  - minimalna składka.

Wartości na 2027 rok są tam, gdzie urząd już je ogłosił. Pozostałe wersje kończą się z końcem okresu, na który je
ogłoszono, a zapytanie o późniejszy dzień daje `found: false`.

Brakuje między innymi:

- karty podatkowej (poza wyłączeniami, w których jest wymieniona);
- tabeli stawek amortyzacyjnych i amortyzacji poza zasadami ogólnymi;
- kwot ulg na robotyzację, ekspansję i innych ulg innowacyjnych (zasady ulg tylko je wymieniają);
- specyfikacji technicznych poza wersją schematu KEDU (treść specyfikacji EWD w ZUS, interfejsy JPK i e-Deklaracji).

Każda zasada wymienia przepisy, których nie opisuje. Pytania, których źródła nie rozstrzygają, są w [docs/pytania-do-eksperta.md](docs/pytania-do-eksperta.md).

## Dane

Dane są w [`data/parameters/`](data/parameters), w plikach YAML pogrupowanych dla wygody edycji (podział na pliki nie jest częścią interfejsu). Parametr to lista wersji o rozłącznych okresach i jednym z rodzajów: `value`, `deadline`, `rule` albo `calendar`. Profile w [`data/profiles.yaml`](data/profiles.yaml) są przykładowe i służą tylko do wybierania parametrów. Z danych można korzystać bez serwera.

## Przegląd źródeł

CI uruchamia dwa skrypty, które niczego nie zmieniają w danych:

- `scripts/sprawdz_cytaty.py` sprawdza, czy każdy cytat nadal jest w oficjalnym tekście. Działa przy każdym PR (z zapisanymi tekstami źródeł), a po scaleniu do `main` i co tydzień pobiera wszystkie teksty od nowa;
- `scripts/wykryj_zmiany.py` działa co tydzień i pyta [API ELI Sejmu](https://api.sejm.gov.pl/eli) o cytowane akty i zgłasza akty uchylone, nowsze teksty jednolite, nowelizacje po cytowanym tekście oraz wersje, które kończą się w ciągu 60 dni bez następczyni.

Gdy skrypt coś znajdzie, zadanie kończy się na czerwono. Niezgodne cytaty są w logu zadania, a lista zmian w aktach w jego podsumowaniu. Nowelizację, która zmienia wartość, obsługujemy nową wersją parametru. Przejrzaną nowelizację bez wpływu na wartości wpisz do [`data/zmiany_sprawdzone.yaml`](data/zmiany_sprawdzone.yaml) z uzasadnieniem.

## Rozwój

Środowisko instaluj w katalogu `.venv` w repozytorium. Z niego korzystają `.mcp.json` (serwer `.venv/bin/fikus`) i hook Stop w `.claude/settings.json`, który po każdej odpowiedzi agenta uruchamia testy.

```bash
git clone https://github.com/tmierzwa/fikus.git && cd fikus
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
python scripts/sprawdz_cytaty.py   # wymaga pdftotext (poppler)
python scripts/wykryj_zmiany.py    # czy cytowane akty się zmieniły (API ELI Sejmu)
```

Najbardziej potrzebne są zgłoszenia błędów w danych i drugie źródła dla wpisów z pewnością `niska`. Doradców podatkowych i księgowych prosimy o odpowiedzi na [pytania do eksperta](https://github.com/tmierzwa/fikus/discussions/categories/pytania-do-ekspert%C3%B3w). Zasady, w tym podpis DCO, są w [CONTRIBUTING.md](CONTRIBUTING.md). Obowiązuje [kodeks postępowania](CODE_OF_CONDUCT.md), a luki bezpieczeństwa zgłaszaj według [SECURITY.md](SECURITY.md).

Nie odpowiadamy na pytania o sytuację konkretnego podatnika. Nie publikuj w zgłoszeniach swoich danych podatkowych.

## Licencje

- Kod: [Apache 2.0](LICENSE).
- Dane w `data/`: [CC BY 4.0](data/LICENSE). Podaj źródło: „Fikus, https://github.com/tmierzwa/fikus”.
- Cytaty w polach `quote` nie są objęte CC BY 4.0, zobacz [NOTICE](NOTICE).

<!-- mcp-name: io.github.tmierzwa/fikus -->
