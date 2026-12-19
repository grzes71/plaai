# Projekt agentów AI i workflow

> Część specyfikacji PLAAI. Dokument główny: [SPEC.md](SPEC.md).

## Klasyfikacja problemów legislacyjnych

Każdy problem musi mieć przypisany typ.

Wymagane typy:

| Typ | Znaczenie | Agent | Faza |
|---|---|---|---|
| BROKEN_REFERENCE | Nieaktualne lub błędne odesłanie | Reference Analyzer | A |
| DEFINITION_INCONSISTENCY | Niespójność definicji | Definition Analyzer | A |
| NORMATIVE_CONFLICT | Potencjalna sprzeczność norm | Conflict Detector | B |
| LEGAL_GAP | Potencjalna luka prawna | Gap Analyzer | B |
| INCOMPLETE_PROCEDURE | Niekompletna procedura | Gap Analyzer | B |
| SANCTION_INCONSISTENCY | Niespójność sankcji | Sanction Analyzer | B |
| TEMPORAL_INCONSISTENCY | Niespójność czasowa | Temporal Analyzer | B |
| SCOPE_INCONSISTENCY | Problem zakresu zastosowania | Conflict Detector, Definition Analyzer | B |
| AMBIGUITY | Wieloznaczność przepisu | brak agenta w PoC | – |
| LEGISLATIVE_TECHNIQUE | Problem techniki legislacyjnej | brak agenta w PoC | – |

Typ, dla którego nie ma agenta, może zostać nadany ręcznie przez użytkownika.

System musi pozwalać na dodawanie nowych typów bez migracji całej logiki aplikacji. Typy są przechowywane jako tekst walidowany wobec listy w `config/analysis.yaml`, a nie jako enum bazy danych.

---

## System agentów AI

### Ogólna zasada

Agenci są wyspecjalizowanymi komponentami wykonującymi określone zadania.

Nie należy tworzyć jednego agenta, któremu przekazuje się cały korpus prawa z poleceniem znalezienia błędów.

Analiza musi być etapowa i kontrolowana.

Każdy agent działa w dwóch krokach:

1. **Wybór kandydatów – deterministyczny kod.** Reguły, zapytania SQL, graf odesłań i wyszukiwanie wektorowe wybierają małe, konkretne zestawy przepisów do oceny. Ten krok nie wywołuje modelu czatu.
2. **Ocena kandydatów – LLM.** Model dostaje tylko wybrane przepisy (oryginalny tekst z identyfikatorami) i zwraca wynik w ustalonym schemacie JSON.

Lista agentów:

| Agent | Faza | Wejście | Wynik |
|---|---|---|---|
| Reference Analyzer | A | Odesłania z `LegalReference` | Kandydaci BROKEN_REFERENCE |
| Definition Analyzer | A | Definicje z `LegalDefinition` | Kandydaci DEFINITION_INCONSISTENCY |
| Legal Reviewer | A | Kandydat z dowodami | Wynik weryfikacji |
| Priority Scoring Agent | A | Zweryfikowany problem | Oceny cząstkowe 0–10 z uzasadnieniami |
| Conflict Detector | B | Pary przepisów | Kandydaci NORMATIVE_CONFLICT, SCOPE_INCONSISTENCY |
| Gap Analyzer | B | Procedury | Kandydaci LEGAL_GAP, INCOMPLETE_PROCEDURE |
| Sanction Analyzer | B | Przepisy sankcyjne i obowiązki | Kandydaci SANCTION_INCONSISTENCY |
| Temporal Analyzer | B | Wersje aktów i nowelizacje | Kandydaci TEMPORAL_INCONSISTENCY |

### Wspólny format kandydata

Każdy agent analizy zwraca listę kandydatów w tym samym formacie (model Pydantic `IssueCandidate`). Pola specyficzne dla typu trafiają do `details`.

```json
{
  "issue_type": "DEFINITION_INCONSISTENCY",
  "title": "Krótki tytuł problemu",
  "summary": "Opis w 2–3 zdaniach",
  "provisions": [
    {
      "logical_provision_id": "DU/2003/1568:art-3:pkt-1",
      "legal_act_version_id": "uuid",
      "quoted_text": "dokładny fragment oryginalnego tekstu",
      "role": "SOURCE"
    }
  ],
  "reasoning": "Uzasadnienie hipotezy",
  "counter_arguments": ["Możliwe argumenty przeciwne"],
  "potential_consequence": "",
  "details": {},
  "self_assessed_confidence": "LOW"
}
```

`role` przyjmuje wartości SOURCE, COMPARED, DEFINITION, REFERENCE_TARGET, TRANSITIONAL. `self_assessed_confidence` (LOW, MEDIUM, HIGH) jest tylko jednym z wejść Confidence Score (zob. [SCORING.md](SCORING.md)). Identyfikatory w przykładzie są ilustracyjne.

### Agent: Definition Analyzer (Faza A)

Zadania:

1. Wyszukiwanie definicji legalnych.
2. Identyfikacja terminów występujących w wielu ustawach.
3. Porównywanie zakresów definicji.
4. Wykrywanie potencjalnych niespójności.
5. Identyfikacja różnic w kontekście stosowania pojęć.

Wybór kandydatów:

1. Grupowanie definicji legalnych według `term_lemma` z różnych aktów.
2. Dodatkowo pary definicji o wysokim podobieństwie wektorowym terminu (próg w `config/analysis.yaml`), np. „obiekt budowlany” i „budowla”.
3. Pomijanie par, których treść definicji jest identyczna po normalizacji.

`details` zawiera: `term`, `differences` (lista różnic zakresu) i `scope_comparison` (czy zakresy stosowania się pokrywają).

Agent musi sprawdzić, czy różne definicje dotyczą różnych zakresów regulacji.

Nie może automatycznie uznać odmiennych definicji za sprzeczność.

### Agent: Conflict Detector (Faza B)

Zadania:

- wyszukiwanie potencjalnie kolidujących norm;
- analiza zakresów zastosowania;
- identyfikacja wyjątków;
- analiza relacji lex specialis;
- analiza relacji lex posterior;
- identyfikacja potencjalnych sprzeczności logicznych.

Agent powinien rozróżniać:

- sprzeczność logiczną;
- konflikt pozorny;
- regulację szczególną;
- regulację ogólną;
- odmienne zakresy zastosowania;
- problem wymagający interpretacji.

### Agent: Reference Analyzer (Faza A)

Zadania:

- ekstrakcja odesłań;
- rozpoznawanie celu odesłania;
- weryfikacja istnienia jednostki docelowej;
- wykrywanie nieaktualnych odesłań;
- wykrywanie odesłań niejednoznacznych.

Nie każde odesłanie do uchylonego przepisu oznacza błąd.

Reguły deterministyczne (M2, `backend/app/services/references.py` i `analysis.py`): kandydatem BROKEN_REFERENCE jest odesłanie ze statusem `TARGET_MISSING` lub `TARGET_REPEALED` z nieuchylonej jednostki analizowanej wersji. Dla precyzji odesłanie nie jest zgłaszane, gdy: wskazuje akt spoza korpusu; odsyła do aktu wskazanego wcześniej („tej ustawy”); po łańcuchu bez nazwy aktu w tym samym zdaniu pada nazwa innego aktu; odesłanie względne otwiera wyliczenie („2) pkt 6 nie stosuje się”); bezpośrednio po łańcuchu stoi słowo nazywające inny akt („art. 212 ust. 1 ustawy, o której mowa…”, „art. 7 dekretu…”, ale nie „niniejszej ustawy”, M3); cel jest niejednoznaczny. Nagłówek jednostki („§ 1.”) nie jest odesłaniem. `fingerprint` problemu BROKEN_REFERENCE obejmuje identyfikator przepisu źródłowego i identyfikator celu odesłania (także nieistniejącego), bo jeden przepis może zawierać kilka błędnych odesłań.

Agent musi uwzględniać przepisy przejściowe, przepisy zastępujące i reguły intertemporalne.

Wybór kandydatów (bez LLM):

1. Odesłanie, którego jednostka docelowa nie istnieje w obowiązującej wersji aktu docelowego.
2. Odesłanie do jednostki z `is_repealed = true`.
3. Odesłanie do aktu z `in_force = NOT_IN_FORCE`.
4. Odesłanie nierozwiązane (`resolution_status = UNRESOLVED`), jeżeli tekst wskazuje konkretny akt i jednostkę.

LLM ocenia tylko kandydatów z punktów 1–4: czy odesłanie jest rzeczywiście błędne, czy wyjaśnia je przepis przejściowy lub zastępujący.

`details` zawiera: `reference_text`, `target_description`, `detection_rule` (numer reguły 1–4).

### Agent: Gap Analyzer (Faza B)

Zadania:

- analiza procedur;
- identyfikacja brakujących etapów;
- identyfikacja brakujących przesłanek;
- analiza wyjątków;
- analiza uprawnień i obowiązków;
- analiza konsekwencji prawnych.

Wykrycie luki wymaga wskazania konkretnego scenariusza, którego regulacja nie obejmuje, oraz wykazania, dlaczego nie jest on objęty innym przepisem.

Brak znalezionego przepisu nie stanowi samodzielnego dowodu luki.

### Agent: Sanction Analyzer (Faza B)

Zadania:

- identyfikacja przepisów sankcyjnych;
- powiązanie sankcji z obowiązkami i zakazami;
- analiza przesłanek odpowiedzialności;
- identyfikacja niejednoznaczności sankcji;
- identyfikacja potencjalnych niespójności.

Agent nie może automatycznie uznawać różnic w wysokości sankcji za błąd legislacyjny.

### Agent: Temporal Analyzer (Faza B)

Zadania:

- porównywanie wersji aktów;
- identyfikowanie zmian;
- analiza dat wejścia w życie;
- analiza utraty mocy;
- analiza przepisów przejściowych;
- identyfikacja potencjalnych niespójności czasowych.

Każda analiza musi mieć parametr `legal_as_of`.

Nie wolno mieszać treści różnych wersji aktu bez jawnego oznaczenia.

### Agent: Legal Reviewer (Faza A)

To najważniejszy etap kontroli jakości.

Jego zadaniem jest próba obalenia wykrytej hipotezy.

Powinien:

1. Sprawdzić wszystkie dowody.
2. Zweryfikować cytaty.
3. Poszukać wyjątków.
4. Sprawdzić definicje legalne.
5. Sprawdzić przepisy szczególne.
6. Sprawdzić przepisy przejściowe.
7. Rozważyć odmienne interpretacje.
8. Wskazać argumenty przeciwko hipotezie.
9. Ocenić, czy problem nadal istnieje.
10. Zaproponować dalszą weryfikację, jeżeli materiał jest niewystarczający.

Możliwe rezultaty:

- CONFIRMED;
- LIKELY;
- PLAUSIBLE;
- UNCONFIRMED;
- REJECTED;
- NEEDS_HUMAN_REVIEW.

Mapowanie rezultatów na statusy problemu opisuje [SCORING.md](SCORING.md#mapowanie-wyników-reviewera).

Reviewer nie może potwierdzić problemu bez dowodów źródłowych.

### Priority Scoring Agent

Agent dostarcza oceny cząstkowe i uzasadnienia.

Końcowy wynik oblicza deterministyczny moduł Python.

LLM nie może bezpośrednio ustalać końcowego wyniku punktowego.

Agent ocenia sześć kryteriów z [SCORING.md](SCORING.md) według rubryk z `config/scoring.yaml` i dla każdego zwraca liczbę całkowitą 0–10 oraz jedno- lub dwuzdaniowe uzasadnienie.

---

## Workflow Fazy A

Workflow jest kodem Pythona w `backend/app/workflows/phase_a.py`, bez LangGraph ([ADR-0009](ADR/0009-workflow-without-langgraph.md)). Gałęzie wykonują się kolejno, ale błąd jednej nie usuwa wyników drugiej. Bez skonfigurowanego providera AI działa tylko etap reguł (jak w M2).

Workflow Fazy A ma następujące węzły. Analizy typów działają równolegle; w Fazie B dochodzą kolejne gałęzie.

```text
START
  |
  v
Load Corpus Snapshot  (wersje aktów wg legal_as_of, parse_quality != FAILED)
  |
  +----------------------------+
  |                            |
  v                            v
Reference Analysis       Definition Analysis
(select -> assess)       (select -> assess)
  |                            |
  +-------------+--------------+
                |
                v
        Merge Candidates
                |
                v
       Evidence Validation   (deterministyczna weryfikacja cytatów)
                |
                v
       Deduplicate Issues
                |
                v
         Legal Reviewer
                |
                v
      Priority Scoring Agent
                |
                v
   Score & Classify (deterministyczny kod)
                |
                v
         Persist Results
                |
                v
               END
```

Weryfikacja cytatów odbywa się przed Legal Reviewerem, żeby nie płacić za weryfikację kandydatów z niepoprawnymi cytatami. Kandydat z cytatem, którego nie da się odnaleźć w zapisanej wersji przepisu, jest odrzucany z powodem `QUOTE_NOT_FOUND` i zapisywany jako artefakt.

Każdy węzeł powinien:

- mieć jasno określone wejście;
- mieć jasno określone wyjście;
- walidować dane przez Pydantic;
- obsługiwać błędy;
- zapisywać wynik pośredni;
- rejestrować czas wykonania i zużycie tokenów.

Nieudana analiza jednego typu nie może powodować utraty wyników pozostałych analiz.

Workflow powinien wspierać ponawianie nieudanych etapów.

Workflow uruchamia worker w tle (zob. [ARCHITECTURE.md](ARCHITECTURE.md#zadania-w-tle)), nigdy proces obsługujący żądanie HTTP.

### Deduplikacja

Kandydaci tego samego problemu są łączeni w obrębie uruchomienia i między uruchomieniami za pomocą `fingerprint`:

```text
fingerprint = sha256(issue_type + "|" + posortowane logical_provision_id z ról SOURCE i COMPARED)
```

1. Jeżeli problem o tym samym `fingerprint` już istnieje, nowy kandydat nie tworzy nowego problemu. Aktualizuje `last_detected_at`, dodaje wpis w `LegalIssueRun` i, jeżeli zmieniły się dowody, ponownie przechodzi weryfikację.
2. Status REJECTED nadany przez użytkownika jest zachowywany przy ponownym wykryciu.
3. Jeżeli problem o istniejącym `fingerprint` nie zostanie wykryty w pełnym uruchomieniu tego samego typu analizy, a którykolwiek z jego przepisów zmienił `content_hash`, problem otrzymuje status RESOLVED (naprawiony nowelizacją). W przeciwnym razie otrzymuje STALE.

### Budżet LLM

Miesięczny limit kosztów AI wynosi **10 USD** i jest ustawiany w `config/analysis.yaml` (`budget.monthly_usd`).

1. Każde wywołanie modelu zapisuje providera, model, zużycie tokenów i koszt wyliczony z cennika w `config/analysis.yaml` (klucz `<AI_PROVIDER>/<model>`). Model bez ceny w cenniku nie może zostać użyty: analiza nie startuje z błędem konfiguracji.
2. Przed uruchomieniem analizy system szacuje koszt na podstawie liczby kandydatów i średniego zużycia tokenów. Jeżeli szacunek przekracza pozostały budżet miesiąca, analiza nie startuje i API zwraca błąd `BUDGET_EXCEEDED` z szacunkiem.
3. W trakcie analizy, po przekroczeniu limitu na uruchomienie (`budget.per_run_usd`) lub limitu miesięcznego, workflow kończy bieżące wywołanie, zapisuje wyniki i kończy się statusem `STOPPED_BUDGET`.
4. Wyniki wywołań są cache'owane po `input_hash` (model, wersja promptu, treść wejścia). Powtórna analiza niezmienionych przepisów nie wywołuje modelu.
5. Embeddingi są liczone raz dla każdego `content_hash` przepisu.
6. Dashboard pokazuje wykorzystanie budżetu w bieżącym miesiącu.

### Provider i modele

Provider AI jest wybierany w `.env` i może zostać zmieniony bez zmian w kodzie ([ADR-0006](ADR/0006-ai-provider-configuration.md)). Wymagane jest API zgodne z OpenAI Chat Completions z obsługą odpowiedzi w formacie JSON.

| Zmienna | Znaczenie |
|---|---|
| `AI_PROVIDER` | Nazwa providera (np. `openai`, `deepseek`, `gemini`), zapisywana przy każdym wywołaniu |
| `AI_API_KEY` | Klucz API |
| `AI_BASE_URL` | Adres API zgodnego z OpenAI; pusty = oficjalne API OpenAI |
| `AI_MODEL` | Model do oceny kandydatów i ocen priorytetu |
| `AI_REVIEWER_MODEL` | Opcjonalny mocniejszy model dla Legal Reviewera (domyślnie `AI_MODEL`) |
| `AI_EMBEDDING_PROVIDER`, `AI_EMBEDDING_API_KEY`, `AI_EMBEDDING_BASE_URL`, `AI_EMBEDDING_MODEL` | Model embeddingów; puste wartości dziedziczą z `AI_*`. Potrzebne, gdy provider czatu nie udostępnia embeddingów (np. DeepSeek) |

Zasady:

1. `AnalysisRun` zapisuje providera i model, a cache wyników uwzględnia je w `input_hash`, więc zmiana providera nie miesza wyników.
2. Zmiana modelu embeddingów wymaga przeliczenia wektorów, bo różne modele mają różny wymiar. Wymiar jest zapisywany przy indeksie, a niezgodność zatrzymuje analizę z czytelnym błędem.
3. Zmiana providera lub modelu jest zmianą wymagającą regresji na Golden Dataset ([QUALITY.md](QUALITY.md#testy-regresyjne)).
4. Konkretne modele wybiera się w zadaniu A-02 na podstawie cenników providerów i zapisuje w ADR.

---

## Weryfikacja dowodów

Każdy problem musi zawierać dowody.

Minimalny zestaw:

- co najmniej jeden przepis źródłowy;
- drugi przepis porównywany, jeżeli problem dotyczy relacji między przepisami;
- oryginalny cytat;
- identyfikator aktu;
- identyfikator jednostki;
- wersja aktu;
- okres obowiązywania;
- URL źródłowy;
- wyjaśnienie znaczenia dowodu.

System musi automatycznie weryfikować, czy cytat rzeczywiście występuje w zapisanej wersji przepisu.

Cytat jest zweryfikowany, gdy po normalizacji białych znaków, cudzysłowów i myślników jest dokładnym podciągiem `original_text` wskazanej jednostki (`LegalProvision`) w wskazanej wersji aktu. Dopasowanie przybliżone nie jest weryfikacją. Wynik weryfikacji (`VERIFIED`, `NOT_FOUND`) zapisuje się przy dowodzie.

Jeżeli cytatu nie można zweryfikować, problem nie może otrzymać statusu CONFIRMED.

Nie wolno tworzyć cytatów na podstawie pamięci modelu.

---

## Wersjonowanie analiz i promptów

Każda analiza musi zapisywać:

- wersję modelu;
- wersję promptu;
- wersję workflow;
- wersję parsera;
- wersję korpusu;
- datę stanu prawnego;
- parametry analizy.

Prompty powinny być przechowywane jako wersjonowane artefakty.

Przykładowa struktura:

```text
backend/app/agents/
    definitions/
        prompts/
            analyze_definition_v1.md
            analyze_definition_v2.md
```

Zmiana promptu nie może nadpisywać poprzedniej wersji.

Wyniki powinny być możliwe do porównania.
