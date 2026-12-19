# Plan implementacji – Faza A

> Część specyfikacji PLAAI. Dokument główny: [SPEC.md](SPEC.md). Etapy 1–8 z [SPEC.md](SPEC.md#plan-implementacji) są tu rozpisane na zadania.

Plan realizuje Fazę A w trzech kamieniach milowych. Najpierw powstaje cienki przekrój end-to-end na dwóch aktach i jednej analizie bez LLM, potem przekrój jest poszerzany o LLM, drugą analizę i pełny korpus Fazy A.

| Kamień milowy | Etapy SPEC | Rezultat | Koszt AI |
|---|---|---|---|
| M1. Fundament | 1 | Pusta aplikacja z logowaniem działa lokalnie i na `plaai.v-app.pl` | 0 USD |
| M2. Przekrój end-to-end | 2, 3, 4, 6, 7 (częściowo) | 2 akty z API → parser → odesłania → BROKEN_REFERENCE regułami → scoring → TOP 10 na dashboardzie | 0 USD |
| M3. Pełna Faza A | 4, 5, 6, 7, 8 | 6 aktów, obie analizy z LLM, Legal Reviewer, budżet, Golden Dataset, raport jakości | ≤ 10 USD/mies. |

Każde zadanie to jeden PR. Zadanie jest skończone, gdy spełnia kryteria akceptacji i ogólne zasady z [DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md): testy przechodzą, migracje są sprawdzone, dokumentacja zaktualizowana.

Rozmiar: S – do pół dnia pracy, M – około dnia, L – kilka dni.

---

## M1. Fundament

| ID | Zadanie | Rozmiar | Zależy od |
|---|---|---|---|
| F-01 | Szkielet repo i Docker Compose (dev) | M | – |
| F-02 | Backend: konfiguracja, logowanie zdarzeń, healthcheck, Alembic | M | F-01 |
| F-03 | Kolejka zadań i worker | M | F-02 |
| F-04 | Konto użytkownika i logowanie | M | F-02 |
| F-05 | Frontend: szkielet, strona logowania, pusty dashboard | M | F-04 |
| F-06 | Produkcja: compose prod, Caddy, backup, wdrożenie na VPS | M | F-05 |
| F-07 | CI w GitHub Actions | S | F-02, F-05 |

### F-01. Szkielet repo i Docker Compose (dev)

Struktura katalogów z [ARCHITECTURE.md](ARCHITECTURE.md#struktura-repozytorium), `docker-compose.yml` z usługami postgres (obraz z pgvector), backend, worker, frontend, `.env.example`, `Makefile` (`up`, `down`, `test`, `lint`, `migrate`), `.gitignore`.

Kryteria akceptacji:

- `make up` uruchamia wszystkie usługi, a `docker compose ps` pokazuje je jako healthy.
- Baza ma trwały wolumen; rozszerzenie `vector` jest dostępne.
- Wersje obrazów i zależności są przypięte.

### F-02. Backend: konfiguracja, logowanie zdarzeń, healthcheck, Alembic

FastAPI z ustawieniami z Pydantic Settings, ładowanie i walidacja `config/*.yaml`, logi JSON, `GET /health` (sprawdza bazę), Alembic z pierwszą migracją, wspólny format błędów i paginacji z [API_SPECIFICATION.md](API_SPECIFICATION.md).

Kryteria akceptacji:

- `GET /health` zwraca 200 przy działającej bazie i 503 bez niej.
- Błędna konfiguracja YAML (np. wagi scoringu nie sumują się do 1,0) zatrzymuje start z czytelnym komunikatem.
- Migracje uruchamiają się automatycznie przy starcie backendu.
- Testy: pytest z bazą testową w kontenerze.

### F-03. Kolejka zadań i worker

Tabela `job` i worker zgodnie z [ADR-0004](ADR/0004-background-jobs.md). Rejestr typów zadań, ponawianie z ograniczonym backoffem, odzyskiwanie zadań po restarcie.

Kryteria akceptacji:

- Zadanie testowe zlecone przez API wykonuje się w workerze, a jego status jest widoczny w bazie.
- Zabicie workera w trakcie zadania nie gubi go: po restarcie zadanie wraca do kolejki.
- Dwa workery nie pobierają tego samego zadania (test integracyjny).

### F-04. Konto użytkownika i logowanie

Model `User`, `scripts/create_user.py`, endpointy `/api/v1/auth/*`, sesja w cookie, limit prób logowania, ochrona wszystkich endpointów poza `/health` i logowaniem.

Kryteria akceptacji:

- Bez sesji każdy endpoint API poza wyjątkami zwraca 401.
- Szósta nieudana próba logowania w ciągu 15 minut zwraca 429.
- Hasło jest przechowywane jako hash argon2.

### F-05. Frontend: szkielet, strona logowania, pusty dashboard

Next.js z TypeScript i Tailwind, klient API generowany z OpenAPI backendu, strona logowania, układ aplikacji z nawigacją, pusty dashboard, słownik etykiet enumów po polsku.

Kryteria akceptacji:

- Niezalogowany użytkownik jest przekierowywany na logowanie.
- Po zalogowaniu widać dashboard z pustym stanem („Brak analiz”).
- Test E2E Playwright: logowanie i wylogowanie.

### F-06. Produkcja: compose prod, Caddy, backup, wdrożenie na VPS

`docker-compose.prod.yml`, konfiguracja Caddy, limity pamięci, `scripts/backup_db.sh` z cronem, instrukcja pierwszego wdrożenia w README, zgodnie z [DEPLOYMENT.md](DEPLOYMENT.md).

Kryteria akceptacji:

- `https://plaai.v-app.pl/health` zwraca 200 z ważnym certyfikatem.
- Port bazy nie jest dostępny z zewnątrz (sprawdzone `nmap` lub `nc` z innej maszyny).
- Kopia zapasowa powstaje i została raz odtworzona na czystej bazie.

Wymaga od właściciela: rekordu DNS `A` dla `plaai.v-app.pl` i dostępu do VPS (wdrożenie wykonuje właściciel lub sesja na jego komputerze).

### F-07. CI w GitHub Actions

Lint (ruff, eslint), typy (mypy lub pyright, tsc), testy backendu i frontendu na każdym PR. Bez wywołań API providera AI i ELI API.

Kryteria akceptacji:

- PR z błędem lintu lub testu ma czerwony status.
- Czas CI poniżej 10 minut.

---

## M2. Przekrój end-to-end (bez LLM)

Cel: pokazać cały przepływ od pobrania aktu do pozycji w TOP 10 na dwóch aktach, zanim pojawi się jakikolwiek koszt AI. Akty startowe: Prawo budowlane i Kodeks postępowania administracyjnego (wzajemne odesłania).

| ID | Zadanie | Rozmiar | Zależy od |
|---|---|---|---|
| D-01 | Weryfikacja ELI API i manifestu | S | F-02 |
| D-02 | Klient `SejmEliProvider` | M | D-01 |
| D-03 | Ingestion: metadane, wersje, treść, hash | M | D-02, F-03 |
| D-04 | Parser HTML i `logical_provision_id` | L | D-03 |
| D-05 | Raport jakości parsera i zestaw testowy | M | D-04 |
| D-06 | Ekstrakcja i rozwiązywanie odesłań | L | D-04 |
| D-07 | Reguły BROKEN_REFERENCE (bez LLM) | M | D-06 |
| D-08 | Problemy, statusy, deduplikacja, scoring | M | D-07 |
| D-09 | Dashboard TOP 10, karta problemu, widok aktu | L | D-08, F-05 |

### D-01. Weryfikacja ELI API i manifestu

Sprawdzenie endpointów z [DATA_SOURCES.md](DATA_SOURCES.md) na aktach z manifestu, uzupełnienie `eli_id` aktów Fazy A wyłącznie na podstawie odpowiedzi API, zapis wyników w [ADR-0001](ADR/0001-legal-data-source.md).

Kryteria akceptacji:

- 6 aktów Fazy A ma zweryfikowane `eli_id` i `enabled: true`.
- ADR-0001 ma uzupełnioną sekcję „Wyniki weryfikacji”.
- Nagrane odpowiedzi API dla 2 aktów startowych są zapisane jako fixtures.

Uwaga: środowisko chmurowe Claude nie ma obecnie dostępu do `api.sejm.gov.pl`. Przed tym zadaniem trzeba dodać ten host do dozwolonych albo wykonać je lokalnie.

### D-02. Klient `SejmEliProvider`

Implementacja interfejsu `LegalSourceProvider` dla ELI API Sejmu: metadane, `text.html`, `struct`, `references`, `/changes/acts`. Limit 1 zapytania na sekundę, retry, cache.

Kryteria akceptacji:

- Testy na nagranych odpowiedziach pokrywają wszystkie metody.
- Brak treści HTML zwraca jawny wynik, nie wyjątek ogólny.
- Test kontraktowy uruchamiany ręcznie (`make test-live`) sprawdza jedno prawdziwe zapytanie.

### D-03. Ingestion: metadane, wersje, treść, hash

Modele `LegalAct` i `LegalActVersion`, zadanie `sync_corpus` w workerze, wybór tekstu według [ADR-0003](ADR/0003-act-version-model.md), SHA-256, idempotentność, `POST /api/v1/acts/sync`.

Kryteria akceptacji:

- Dwukrotne uruchomienie synchronizacji nie tworzy duplikatów.
- Zmiana treści w źródle (symulowana w teście) tworzy nową wersję i zachowuje poprzednią.
- `GET /api/v1/acts` zwraca 2 akty startowe z wersjami.

### D-04. Parser HTML i `logical_provision_id`

Parser HTML do hierarchii jednostek z [DATA_SOURCES.md](DATA_SOURCES.md#parsowanie-aktów-prawnych), model `LegalProvision`, identyfikatory logiczne według zasad 1–6, zachowanie oryginalnego tekstu i offsetów.

Kryteria akceptacji:

- Ten sam przepis w dwóch wersjach aktu ma ten sam `logical_provision_id`.
- Jednostki wstawione (`art-5a`) i uchylone są poprawnie rozpoznane w testach.
- Złożenie `original_text` jednostek odtwarza tekst aktu bez utraty treści (test na fixtures).

### D-05. Raport jakości parsera i zestaw testowy

Porównanie z `struct`, `parse_quality`, `parse_report`, zestaw testowy parsera z [QUALITY.md](QUALITY.md) dla 2 aktów startowych (rozszerzany do 5 w M3).

Kryteria akceptacji:

- Co najmniej 98% artykułów i 95% ustępów rozpoznanych na zestawie testowym.
- Akt z błędami hierarchii dostaje `DEGRADED` lub `FAILED`.

### D-06. Ekstrakcja i rozwiązywanie odesłań

Rozpoznawanie odesłań wewnętrznych i zewnętrznych w tekście (wyrażenia regularne i gramatyka dla polskich wzorców „art. X ust. Y pkt Z”, „ustawy z dnia …”), model `LegalReference`, rozwiązywanie do `logical_provision_id`.

Kryteria akceptacji:

- Precision ekstrakcji co najmniej 95% na 100 ręcznie sprawdzonych odesłaniach z aktów startowych.
- Odesłania, których celu nie da się ustalić, mają `resolution_status = UNRESOLVED`, a nie zgadnięty cel.
- Widok aktu w API pokazuje odesłania wychodzące i przychodzące.

### D-07. Reguły BROKEN_REFERENCE (bez LLM)

Reguły 1–4 z [AGENT_DESIGN.md](AGENT_DESIGN.md#agent-reference-analyzer-faza-a), format `IssueCandidate`, weryfikacja cytatów, zapis `AnalysisRun` i artefaktów. Workflow z jedną gałęzią.

Kryteria akceptacji:

- `POST /api/v1/analyses` uruchamia analizę w workerze i zwraca `202`.
- Każdy kandydat ma zweryfikowany cytat i wskazanie reguły.
- Analiza nie wywołuje modelu AI (sprawdzone testem).

### D-08. Problemy, statusy, deduplikacja, scoring

`LegalIssue` i powiązane encje, `fingerprint`, statusy i historia, Priority Score i Confidence Score z [SCORING.md](SCORING.md). W M2 oceny cząstkowe dla reguł są stałymi z `config/scoring.yaml` (bez Priority Scoring Agent), a wynik Reviewera to `UNCONFIRMED`.

Kryteria akceptacji:

- Ponowna analiza nie tworzy duplikatów problemów.
- Zmiana statusu przez `PATCH /issues/{id}` zapisuje historię z powodem.
- Testy jednostkowe scoringu i reguł TOP 10 pokrywają progi i remisy.

### D-09. Dashboard TOP 10, karta problemu, widok aktu

Widoki z [FRONTEND.md](FRONTEND.md): TOP 10 i sekcja „Wymaga weryfikacji”, lista problemów z filtrami, karta problemu z cytatami i linkiem do przepisu, widok aktu ze strukturą i odesłaniami, widok analizy.

Kryteria akceptacji:

- Test E2E: uruchomienie analizy, pojawienie się problemu, przejście do przepisu.
- Każdy cytat na karcie problemu ma link do jednostki w widoku aktu.

**Koniec M2:** wdrożenie na VPS i przegląd przez właściciela. Problemy z reguł trafiają do sekcji „Wymaga weryfikacji”, bo nie przeszły jeszcze Reviewera.

Stan realizacji (2026-12-19): D-01..D-09 zrealizowane. Uwaga: stałe oceny reguł (`config/scoring.yaml`, `rule_scores`) dają Priority Score 44, poniżej progu sekcji „Wymaga weryfikacji” (70). Zamiast zawyżać oceny, dashboard ma dodatkową sekcję „Wykryte, czekające na ocenę” z problemami o statusie NEEDS_HUMAN_REVIEW. Na tekstach z 2024 r. reguły zgłaszają 3 kandydatów w Prawie budowlanym i 0 w KPA.

---

## M3. Pełna Faza A (z LLM)

| ID | Zadanie | Rozmiar | Zależy od |
|---|---|---|---|
| A-01 | Integracja z providerem AI, rejestr promptów, budżet | M | D-08 |
| A-02 | Wybór modeli i szacunek kosztu (ADR) | S | A-01 |
| A-03 | Ocena LLM kandydatów BROKEN_REFERENCE | M | A-01 |
| A-04 | Ekstrakcja definicji legalnych | M | D-04 |
| A-05 | Embeddingi i wyszukiwanie hybrydowe | M | A-01, D-04 |
| A-06 | Definition Analyzer | L | A-04, A-05 |
| A-07 | Legal Reviewer i mapowanie statusów | L | A-03 |
| A-08 | Priority Scoring Agent | M | A-07 |
| A-09 | Rozszerzenie korpusu do 6 aktów | M | D-05 |
| A-10 | Golden Dataset Fazy A i ewaluacja | L | A-06, A-08 |
| A-11 | Raport jakości Fazy A | S | A-10 |

### A-01. Integracja z providerem AI, rejestr promptów, budżet

Klient API zgodnego z OpenAI (SDK `openai` z `base_url` z `.env`, [ADR-0006](ADR/0006-ai-provider-configuration.md)) z zapisem providera, modelu, tokenów i kosztu, cennik w `config/analysis.yaml`, prompty jako wersjonowane pliki, cache po `input_hash`, strażnik budżetu (miesięczny i na uruchomienie), `GET /api/v1/budget`, widżet budżetu na dashboardzie.

Kryteria akceptacji:

- Analiza, której szacunek przekracza pozostały budżet, nie startuje (`BUDGET_EXCEEDED`).
- Przekroczenie limitu w trakcie kończy analizę statusem `STOPPED_BUDGET` z zachowaniem wyników.
- Powtórna analiza niezmienionych przepisów ma zerowy koszt (cache).

### A-02. Wybór modeli i szacunek kosztu (ADR)

Wybór modelu oceny, modelu Reviewera i modelu embeddingów na podstawie aktualnych cenników providerów (np. OpenAI, DeepSeek, Gemini). Pomiar kosztu na 2 aktach startowych i ekstrapolacja na 6 aktów.

Kryteria akceptacji:

- ADR z wybranymi modelami, cenami i szacunkiem: pełna analiza Fazy A mieści się w 5 USD, zostawiając zapas na regresję.

### A-03. Ocena LLM kandydatów BROKEN_REFERENCE

Prompt i schemat oceny kandydatów z reguł: czy odesłanie jest rzeczywiście błędne, czy wyjaśnia je przepis przejściowy lub zastępujący.

Kryteria akceptacji:

- Wynik modelu jest walidowany przez Pydantic; niepoprawna odpowiedź jest ponawiana raz, potem zapisywana jako błąd węzła.
- Cytaty zwrócone przez model przechodzą weryfikację lub kandydat jest odrzucany.

### A-04. Ekstrakcja definicji legalnych

Rozpoznawanie słowników ustawowych („Ilekroć w ustawie jest mowa o …”) i definicji w treści, zakres definicji, `term_lemma` (biblioteka do lematyzacji polskiej, wybór w ADR).

Kryteria akceptacji:

- Recall co najmniej 90% na ręcznie sprawdzonych słownikach ustawowych 6 aktów Fazy A.
- Każda definicja wskazuje jednostkę źródłową i zakres.

### A-05. Embeddingi i wyszukiwanie hybrydowe

Embeddingi przepisów i terminów (raz na `content_hash`), indeks pgvector, wyszukiwanie łączące pełnotekstowe PostgreSQL i wektorowe.

Kryteria akceptacji:

- Embeddingi korpusu Fazy A kosztują poniżej 0,50 USD i nie są liczone ponownie dla niezmienionych przepisów.

### A-06. Definition Analyzer

Wybór kandydatów (grupowanie po `term_lemma` i podobieństwie), prompt porównania zakresów, `details` według [AGENT_DESIGN.md](AGENT_DESIGN.md#agent-definition-analyzer-faza-a), gałąź workflow równoległa do odesłań.

Kryteria akceptacji:

- Pary identycznych definicji nie trafiają do LLM.
- Błąd gałęzi definicji nie powoduje utraty wyników gałęzi odesłań.

### A-07. Legal Reviewer i mapowanie statusów

Prompt próby obalenia hipotezy, dostęp do przepisów przejściowych i definicji przez wyszukiwanie, zapis `LegalIssueReview`, mapowanie wyników z [SCORING.md](SCORING.md#mapowanie-wyników-reviewera).

Kryteria akceptacji:

- Reviewer nie może zwrócić CONFIRMED bez co najmniej jednego zweryfikowanego cytatu (walidacja w kodzie).
- Karta problemu pokazuje argumenty za i przeciw oraz pełny wynik Reviewera.

### A-08. Priority Scoring Agent

Prompt z rubrykami z `config/scoring.yaml`, oceny 0–10 z uzasadnieniami, `score_rationales`.

Kryteria akceptacji:

- Dwa uruchomienia na tym samym problemie dają oceny różniące się o nie więcej niż 1 punkt w każdym kryterium (test stabilności na 10 problemach).

### A-09. Rozszerzenie korpusu do 6 aktów

Włączenie pozostałych 4 aktów Fazy A, rozszerzenie zestawu testowego parsera do 5 aktów, poprawki parsera.

Kryteria akceptacji:

- Wszystkie 6 aktów ma `parse_quality` równe `OK` lub udokumentowany powód `DEGRADED`.

### A-10. Golden Dataset Fazy A i ewaluacja

Format z [QUALITY.md](QUALITY.md#golden-dataset), skrypt ewaluacji liczący Precision, Recall, F1 i poprawność cytatów, `make eval` (ręcznie, z budżetem).

Kryteria akceptacji:

- 20–30 przypadków zatwierdzonych przez właściciela, co najmniej 1/3 negatywnych.
- Wynik ewaluacji jest zapisywany do pliku i porównywany z poprzednim.

Wymaga od właściciela: zatwierdzenia oczekiwanych wyników przypadków.

### A-11. Raport jakości Fazy A

Raport z metrykami, kosztami, przykładami błędów i rekomendacją, czy przejść do Fazy B.

Stan realizacji (2026-12-19): A-01..A-09 zrealizowane w kodzie, testowane z atrapą providera. Decyzje do zatwierdzenia: modele i koszt ([ADR-0007](ADR/0007-phase-a-models-and-cost.md), ok. 0,40 USD za pełną analizę 6 aktów), lematyzacja terminów ([ADR-0008](ADR/0008-term-lemmatization.md)), workflow bez LangGraph ([ADR-0009](ADR/0009-workflow-without-langgraph.md)). A-10: 21 proponowanych przypadków w `backend/tests/golden/` (czekają na zatwierdzenie) i `make eval`. A-11: wstępny raport [docs/reports/PHASE_A_QUALITY.md](reports/PHASE_A_QUALITY.md); metryki z LLM po pierwszym uruchomieniu z prawdziwymi kluczami. Wszystkie wyniki są częściowe (ADR-0003), więc TOP 10 zostaje puste do czasu obsługi tekstów PDF.

---

## Kolejność i równoległość

```text
M1:  F-01 → F-02 → F-03
               ├→ F-04 → F-05 → F-06
               └→ F-07
M2:  D-01 → D-02 → D-03 → D-04 → D-05
                            └→ D-06 → D-07 → D-08 → D-09
M3:  A-01 → A-02, A-03 → A-07 → A-08
     A-04, A-05 → A-06
     A-09 (równolegle po D-05)
     A-06 + A-08 → A-10 → A-11
```

## Rzeczy potrzebne od właściciela

| Kiedy | Co |
|---|---|
| Przed F-06 | Rekord DNS `A` dla `plaai.v-app.pl`, dostęp do VPS |
| Przed D-01 | Zgoda na dostęp środowiska do `api.sejm.gov.pl` albo wykonanie weryfikacji lokalnie |
| Przed A-01 | Wybrany provider, klucz `AI_API_KEY` w `.env` na VPS i limit wydatków w panelu providera |
| W A-10 | Zatwierdzenie przypadków Golden Dataset |
