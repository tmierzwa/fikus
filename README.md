<h1 align="center">
  <img src="https://raw.githubusercontent.com/tmierzwa/fikus/main/docs/fikus-logo.png" width="200" alt="Fikus">
</h1>

<p align="center">
  Serwer MCP z parametrami przepisów dla JDG w Polsce. Każda wartość ma źródło, cytat i poziom pewności.
</p>

<p align="center">
  <a href="https://pypi.org/project/fikus/"><img src="https://img.shields.io/pypi/v/fikus" alt="PyPI"></a>
  <a href="https://github.com/tmierzwa/fikus/actions/workflows/testy.yml"><img src="https://github.com/tmierzwa/fikus/actions/workflows/testy.yml/badge.svg" alt="testy"></a>
  <a href="https://github.com/tmierzwa/fikus/blob/main/LICENSE"><img src="https://img.shields.io/badge/kod-Apache%202.0-blue" alt="Kod: Apache 2.0"></a>
  <a href="https://github.com/tmierzwa/fikus/blob/main/data/LICENSE"><img src="https://img.shields.io/badge/dane-CC%20BY%204.0-green" alt="Dane: CC BY 4.0"></a>
</p>

Fikus daje agentowi AI i aplikacji księgowej stawki, progi, terminy, dni wolne i zasady obliczeń potrzebne do rozliczenia jednoosobowej działalności gospodarczej: składki ZUS i zdrowotną, ryczałt, podatek liniowy i skalę, VAT, JPK i zeznania roczne.

- Każda wartość ma okres obowiązywania i źródło pierwotne (Dz.U., M.P., komunikat ZUS albo MF) z dosłownym cytatem, który skrypt co tydzień sprawdza w oficjalnym tekście.
- Każda wartość ma poziom pewności wyliczony z dowodów. Agent wie, kiedy wartość trzeba jeszcze sprawdzić.
- Serwer niczego nie liczy. Zasady obliczeń opisuje krokami z podstawą prawną, a liczy klient.
- Działa lokalnie przez stdio, tylko czyta dołączone dane i nie łączy się z siecią. Nie wymaga kluczy API ani konfiguracji.

*In English: Fikus is an MCP server with Polish tax and social-security parameters for sole proprietors (JDG): rates, thresholds, deadlines and calculation rules, each with its period of validity, a primary source with a verbatim quote and a confidence level. Content is in Polish.*

> [!WARNING]
> Fikus nie jest doradztwem podatkowym ani prawnym. Dane mogą być błędne, niepełne albo nieaktualne i są udostępnione „tak jak są”, bez gwarancji. Przed złożeniem deklaracji lub zapłatą sprawdź wartość w podanym źródle, zwłaszcza gdy pewność jest `niska` albo `średnia`.
>
> *Fikus is not tax or legal advice. The data may be wrong or out of date and is provided as is, without warranty. Always check the cited source.*

## Instalacja

Potrzebny jest [uv](https://docs.astral.sh/uv/getting-started/installation/) (poza Claude Desktop z paczką `.mcpb`). Pierwszy start trwa dłużej, bo uv pobiera Pythona i zależności.

[![Zainstaluj w Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=fikus&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJmaWt1c0BsYXRlc3QiXX0%3D)
[![Zainstaluj w VS Code](https://img.shields.io/badge/VS_Code-Zainstaluj-0098FF?style=flat-square&logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=fikus&config=%7B%22type%22%3A%22stdio%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22fikus%40latest%22%5D%7D)
[![Zainstaluj w VS Code Insiders](https://img.shields.io/badge/VS_Code_Insiders-Zainstaluj-24bfa5?style=flat-square&logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=fikus&config=%7B%22type%22%3A%22stdio%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22fikus%40latest%22%5D%7D&quality=insiders)

**Claude Code.** Plugin instaluje serwer razem ze skillem `parametry-jdg`, który mówi agentowi, jak korzystać z narzędzi:

```bash
claude plugin marketplace add tmierzwa/fikus
```

```bash
claude plugin install fikus@fikus
```

Sam serwer, bez skilla (zamiast pluginu, nie razem z nim, bo agent dostałby te same narzędzia dwa razy). `-s user` udostępnia go we wszystkich projektach:

```bash
claude mcp add -s user fikus -- uvx fikus@latest
```

**Claude Desktop.** Pobierz plik `fikus-X.Y.Z.mcpb` z [ostatniego wydania](https://github.com/tmierzwa/fikus/releases/latest) i otwórz go dwuklikiem albo przez Ustawienia → Rozszerzenia (Settings → Extensions). Pythona i zależności Claude Desktop instaluje sam. Paczka ma dane z jednej wersji, więc po nowym wydaniu instalujesz nowy plik.

<details>
<summary><b>Inne klienty: VS Code, Codex, Gemini CLI, plik konfiguracyjny</b></summary>

VS Code z wiersza poleceń:

```bash
code --add-mcp '{"name":"fikus","type":"stdio","command":"uvx","args":["fikus@latest"]}'
```

Codex:

```bash
codex mcp add fikus -- uvx fikus@latest
```

Gemini CLI:

```bash
gemini mcp add -s user fikus uvx fikus@latest
```

Każdy klient MCP z konfiguracją w pliku JSON (także Claude Desktop bez paczki):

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

Bez uv: Python 3.11 lub nowszy, `pip install fikus` i polecenie `fikus`.

</details>

### Wersje i aktualizacje

Dane są częścią paczki, więc nowe wartości przychodzą z nowymi wersjami. `fikus@latest` przy każdym starcie sprawdza, czy na PyPI jest nowsza wersja; bez `@latest` uv może uruchamiać wersję z pamięci podręcznej. Żeby aktualizować świadomie, przypnij wersję (`uvx fikus@X.Y.Z`) i zmieniaj ją po przeczytaniu [listy zmian](https://github.com/tmierzwa/fikus/blob/main/CHANGELOG.md). Plugin Claude Code przypina wersję, z którą go wydano; nową wersję pluginu instaluje `claude plugin update fikus@fikus`. Serwer jest też w [MCP Registry](https://registry.modelcontextprotocol.io) jako `io.github.tmierzwa/fikus`.

### Sprawdzenie, problemy i odinstalowanie

- Czy działa: w Claude Code `claude mcp list` (albo `/mcp` w sesji) pokazuje serwer `fikus` jako połączony. Potem zapytaj agenta na przykład o limit zwolnienia z VAT.
- Klient nie widzi `uvx` (częste w aplikacjach okienkowych na macOS): wpisz w polu `command` pełną ścieżkę z `which uvx`.
- Odinstalowanie: `claude plugin uninstall fikus@fikus` albo `claude mcp remove -s user fikus`; w innych klientach usuń wpis `fikus` z konfiguracji.

## Przykładowe pytania

Po instalacji wystarczy zapytać agenta zwykłym językiem:

- Ile wynosi minimalna składka zdrowotna w 2027 r. i skąd jest ta kwota?
- Jakie terminy mam w styczniu na ryczałcie z VAT kwartalnym?
- Do kiedy trzeba było złożyć JPK_V7M za grudzień 2025 r.?
- Jak obliczyć składkę zdrowotną na podatku liniowym? Podaj kroki i przepisy.
- Jak zmieniała się minimalna podstawa składek ZUS między 2026 a 2027 r.?
- Jaki jest limit zwolnienia z VAT i czy ta wartość jest w pełni potwierdzona?
- Która wersja schematu JPK_V7M obowiązuje za luty?

## Jak agent korzysta z Fikusa

1. Szuka parametru po słowach: `list_parameters(query="składka zdrowotna", tax_form="liniowy")`. Dostaje skrót: wartość, okres i pewność.
2. Pobiera wartość, której użyje, na dzień, którego dotyczy obowiązek: `get_parameter(id, as_of)`. Wynik ma źródła z cytatami i pewność.
3. Przy zasadzie obliczeń wykonuje kroki sam i pobiera wartości, których kroki używają. Parametry z `see_also`, jeśli są, opisują sprawy, których zasada nie rozstrzyga.
4. Termin bierze z `deadlines` i sam przesuwa go z dnia wolnego według zasady przesunięcia.
5. W odpowiedzi podaje źródło i poziom pewności. Przy pewności `niska` mówi, że wartość trzeba sprawdzić.

Instrukcje serwera opisują ten sposób pracy w skrócie każdemu klientowi MCP. Skill `parametry-jdg` w pluginie Claude Code opisuje go dokładniej.

## Narzędzia

Wszystkie narzędzia tylko czytają dane (`readOnlyHint`) i zwracają wynik w `structuredContent` zgodny z `outputSchema`.

| Narzędzie | Co zwraca |
| --- | --- |
| `list_parameters(query, profil, ids, kind, as_of, detail, cursor)` | wyszukiwanie parametrów po słowach (bez względu na wielkość liter, polskie znaki i końcówki; najlepiej dopasowane najpierw), sytuacji, rodzaju albo identyfikatorach. Domyślnie skrót: wartość, okres i pewność |
| `get_parameter(id, as_of, detail)` | wartość albo zasadę obowiązującą danego dnia, ze źródłami, cytatami i pewnością; `detail="standard"` bez cytatów i dowodów |
| `get_history(id, start, end, detail, cursor)` | wszystkie wersje parametru, które obowiązują choćby jeden dzień w okresie (np. w roku rozliczenia), od najstarszej. Domyślnie skrót; bez wersji w okresie wynik ma powód w `reason` |
| `deadlines(year, month, profil)` | reguły terminów w miesiącu albo, bez `month`, w całym roku (każda reguła raz z listą miesięcy `months`), dni wolne i zasadę przesunięcia z jej późniejszymi wersjami (`shift_rule_changes`). Datę liczy klient. Termin JPK zależy od rozliczenia VAT, a termin zaliczki od sposobu jej wpłacania; bez profilu wynik ma wszystkie terminy. Źródła są bez cytatów (pełne daje `get_parameter`) |
| `get_schema(form, as_of)` | wersję schematu XSD deklaracji z adresem pliku (`xsd_url`) albo wzór formularza |
| `list_profiles()` | pola profilu (`tax_form`, `vat`, `zus`, `zaliczki`) z dozwolonymi wartościami i profile przykładowe; `covered: false` przy wartości, dla której dane nie mają osobnych parametrów |
| `changes(since, ids, profil, detail, cursor)` | wersje parametrów sprawdzone od podanej daty (liczy się data sprawdzenia, a nie wejścia przepisu w życie), dla klientów, które przechowują kopię wartości. Domyślnie bez wartości |

- **Daty** mają format `RRRR-MM-DD`. Bez `as_of` obowiązuje dzisiejsza data w Polsce.
- **Profil**, czyli sytuację z pytania, podajesz polami `tax_form`, `vat`, `zus` i `zaliczki`, także tylko tymi, które znasz, albo identyfikatorem profilu przykładowego (`profile`), gdy wszystkie jego pola pasują. Brakujące pole niczego nie wyklucza: wynik ma wtedy `profile_partial: true`, a `unresolved_fields` wymienia pola, od których zależy część wyniku (terminy mają też `applies_to`). Gdy dane nie mają osobnych parametrów dla podanej wartości (dziś: VAT zwolniony), wynik ma `scope_warning`. Pola to kategorie z przepisów, a nie dane podatnika.
- **Poziomy szczegółowości** list (`detail`): `index` (spis z powiązaniami: `related` i `used_by`), `summary` (domyślny), `standard` (kroki, notatki i źródła bez cytatów) i `full`. Strona ma do 40 tys. znaków; dalszą część wskazuje `next_cursor`.
- **Błędy.** Przy nieznanym parametrze komunikat podaje do pięciu najbliższych identyfikatorów i wskazuje wyszukiwanie. Zła wartość pola, profil razem z polami albo zła data dają błąd z opisem, co poprawić. Brak wersji na dany dzień nie jest błędem: wynik ma `found: false` i powód w `reason`. Tak samo `get_schema` odpowiada na symbol formularza, którego nie ma w danych.

<details>
<summary><b>Schematy deklaracji w <code>get_schema</code></b></summary>

- `get_schema` zna schematy JPK_V7M, JPK_V7K, JPK_PKPIR, JPK_EWP, PIT-36, PIT-36L i PIT-28, schemat KEDU dokumentów ubezpieczeniowych ZUS i wzór formularza ZUS_DRA (bez schematu XSD). Przyjmuje symbol z łącznikiem albo podkreśleniem, wielkimi albo małymi literami (PIT-36L, pit_36l). Dla JPK_V7M i JPK_V7K dniem jest pierwszy dzień okresu rozliczeniowego, dla zeznań PIT pierwszy dzień roku podatkowego, a dla ZUS_DRA dzień złożenia dokumentu. Dla JPK_PKPIR, JPK_EWP i KEDU to, od kiedy stosuje się wersję, opisuje notatka wersji.
- `xsd_url` w `get_schema` to adres, pod którym urząd udostępnia plik XSD. Dla JPK_V7M, JPK_V7K i zeznań PIT to adres schematu w Centralnym Repozytorium Wzorów Dokumentów Elektronicznych, a dla JPK_PKPIR i JPK_EWP adres pliku na gov.pl. Nie jest to przestrzeń nazw schematu i może się zmienić bez nowej wersji struktury.

</details>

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

| Poziom | Co znaczy dla Ciebie |
| --- | --- |
| `wysoka` | cytat ze źródła pierwotnego i co najmniej dwa inne dowody, bez otwartych pytań |
| `średnia` | ten sam komplet dowodów, ale otwarte pytanie (`confidence.open_issue`) o przypadek brzegowy; jeśli ten przypadek Cię nie dotyczy, wartość ma pełny komplet dowodów |
| `niska` | niepełny komplet dowodów albo otwarte pytanie o samą wartość; sprawdź źródło, zanim na niej oprzesz rozliczenie |

| Dowód | Znaczenie |
| --- | --- |
| `cytat` | dosłowny fragment źródła pierwotnego (ISAP/ELI, M.P., komunikat ZUS lub MF), sprawdzany skryptem w oficjalnym tekście |
| `drugie_zrodlo` | niezależne albo kontrolne źródło z własnym cytatem, które samo podaje tę samą wartość i jest innym dokumentem niż źródło pierwotne |
| `agent` | sprawdzenie przez osobnego agenta, który porównał wpis ze źródłami |
| `deklaracje` | zgodność z deklaracją przyjętą przez urząd |
| `ekspert` | odpowiedź doradcy podatkowego lub księgowej |

Pole `not_covered` mówi, czego wartość albo zasada nie rozstrzyga, a pewność dotyczy wtedy tylko reszty. Jeśli taka sprawa Cię dotyczy, sama wartość albo zasada nie wystarczy; parametry z `see_also`, gdy są, opisują te sprawy, każdy z własną pewnością. Przy zasadzie obliczeń i wartości złożonej z kilku pól kroki albo pola bez drugiego dokumentu są w `confidence.unconfirmed_fields`. Szczegółowe zasady potwierdzania są w [docs/pewnosc.md](https://github.com/tmierzwa/fikus/blob/main/docs/pewnosc.md).

## Zakres

Dane obejmują trzy formy opodatkowania: ryczałt od przychodów ewidencjonowanych, podatek liniowy i skalę podatkową. Pełny zakres jest od 2026 r.; część parametrów ma wersje wcześniejsze, najdalej od 1 stycznia 2024 r. Dni wolne są na 2026 i 2027 rok. Dla dnia bez wersji wynik ma `found: false`.

<details>
<summary><b>Lista parametrów</b></summary>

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

</details>

Wartości na 2027 rok są tam, gdzie ogłoszono już akt albo komunikat, z którego wynikają. Pozostałe wersje kończą się z końcem okresu, na który je
ogłoszono, a zapytanie o późniejszy dzień daje `found: false`.

Brakuje między innymi:

- karty podatkowej (poza wyłączeniami, w których jest wymieniona);
- tabeli stawek amortyzacyjnych i amortyzacji poza zasadami ogólnymi;
- kwot ulg na robotyzację, ekspansję i innych ulg innowacyjnych (zasady ulg tylko je wymieniają);
- specyfikacji technicznych poza wersją schematu KEDU (treść specyfikacji EWD w ZUS, interfejsy JPK i e-Deklaracji).

Każda zasada wymienia przepisy, których nie opisuje. Pytania, których źródła nie rozstrzygają, są w [docs/pytania-do-eksperta.md](https://github.com/tmierzwa/fikus/blob/main/docs/pytania-do-eksperta.md).

## Bezpieczeństwo i prywatność

- Serwer działa lokalnie przez stdio i tylko czyta dane dołączone do paczki. Nie łączy się z siecią, nie zapisuje plików i nie przyjmuje połączeń. Z siecią łączy się tylko uv, gdy przy starcie sprawdza i pobiera wersję.
- Narzędzia przyjmują tylko kategorie z przepisów (pola profilu, daty, identyfikatory). Nie potrzebują kwot, NIP, PESEL ani danych osobowych i nigdzie ich nie wysyłają.
- Pola `quote`, `note` i opisy kroków to tekst z repozytorium i ze źródeł. Instrukcje serwera każą agentowi traktować je jak dane, a nie polecenia.
- Każda zmiana danych przechodzi przez PR z podpisem DCO, testami i sprawdzeniem cytatów. Paczki na PyPI publikuje workflow wydania przez Trusted Publishing (bez tokenów), z atestacją pochodzenia (Sigstore).
- Luki zgłaszaj prywatnie według [SECURITY.md](https://github.com/tmierzwa/fikus/blob/main/SECURITY.md).

## Biblioteka Pythona

Z danych można korzystać bez serwera, po `pip install fikus` (Python 3.11 lub nowszy):

```python
from datetime import date
from fikus.store import Store

store = Store()
store.get("zdrowotna.minimum", date(2027, 3, 1))              # wersja na dzień, ze źródłami i pewnością
store.for_profile("przyklad_liniowy", date(2027, 3, 1))       # parametry profilu przykładowego
store.deadlines("przyklad_ryczalt", 2027, 1)                  # terminy miesiąca
store.changes(date(2026, 11, 1))                              # wersje sprawdzone od dnia
```

To interfejs wewnętrzny serwera; kształt wyników może się zmienić między wersjami, a zmiany opisuje lista zmian.

## Dane

Dane są w [`data/parameters/`](https://github.com/tmierzwa/fikus/blob/main/data/parameters), w plikach YAML pogrupowanych dla wygody edycji (podział na pliki nie jest częścią interfejsu). Parametr to lista wersji o rozłącznych okresach i jednym z rodzajów: `value`, `deadline`, `rule` albo `calendar`. Profile w [`data/profiles.yaml`](https://github.com/tmierzwa/fikus/blob/main/data/profiles.yaml) są przykładowe i służą tylko do wybierania parametrów.

### Przegląd źródeł

CI uruchamia dwa skrypty, które niczego nie zmieniają w danych:

- `scripts/sprawdz_cytaty.py` sprawdza, czy każdy cytat nadal jest w oficjalnym tekście. Działa przy każdym PR (z zapisanymi tekstami źródeł), a po scaleniu do `main` i co tydzień pobiera wszystkie teksty od nowa;
- `scripts/wykryj_zmiany.py` działa co tydzień i pyta [API ELI Sejmu](https://api.sejm.gov.pl/eli) o cytowane akty i zgłasza akty uchylone, nowsze teksty jednolite, nowelizacje po cytowanym tekście oraz wersje, które kończą się w ciągu 60 dni bez następczyni.

Gdy skrypt coś znajdzie, zadanie kończy się na czerwono. Niezgodne cytaty są w logu zadania, a lista zmian w aktach w jego podsumowaniu. Nowelizację, która zmienia wartość, obsługujemy nową wersją parametru. Przejrzana nowelizacja bez wpływu na wartości trafia do [`data/zmiany_sprawdzone.yaml`](https://github.com/tmierzwa/fikus/blob/main/data/zmiany_sprawdzone.yaml).

## Rozwój

```bash
git clone https://github.com/tmierzwa/fikus.git && cd fikus
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
python scripts/sprawdz_cytaty.py   # wymaga pdftotext (poppler)
python scripts/wykryj_zmiany.py    # czy cytowane akty się zmieniły (API ELI Sejmu)
```

Środowisko, evale i zasady przygotowania zmiany opisuje [CONTRIBUTING.md](https://github.com/tmierzwa/fikus/blob/main/CONTRIBUTING.md).

Najbardziej potrzebne są zgłoszenia błędów w danych i drugie źródła dla wpisów z pewnością `niska`. Doradców podatkowych i księgowych prosimy o odpowiedzi na [pytania do eksperta](https://github.com/tmierzwa/fikus/discussions/categories/pytania-do-ekspert%C3%B3w). Każdy commit ma podpis DCO. Obowiązuje [kodeks postępowania](https://github.com/tmierzwa/fikus/blob/main/CODE_OF_CONDUCT.md).

Nie odpowiadamy na pytania o sytuację konkretnego podatnika. Nie publikuj w zgłoszeniach swoich danych podatkowych.

## Licencje

- Kod: [Apache 2.0](https://github.com/tmierzwa/fikus/blob/main/LICENSE).
- Dane w `data/`: [CC BY 4.0](https://github.com/tmierzwa/fikus/blob/main/data/LICENSE). Podaj źródło: „Fikus, https://github.com/tmierzwa/fikus”.
- Cytaty w polach `quote` nie są objęte CC BY 4.0, zobacz [NOTICE](https://github.com/tmierzwa/fikus/blob/main/NOTICE).

<!-- mcp-name: io.github.tmierzwa/fikus -->
