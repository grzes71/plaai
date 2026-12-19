# Architektura

> Część specyfikacji PLAAI. Dokument główny: [SPEC.md](SPEC.md).

## Stos technologiczny

| Warstwa | Technologia |
|---|---|
| Backend | Python 3.12+ |
| API | FastAPI |
| Walidacja | Pydantic |
| ORM | SQLAlchemy 2 |
| Migracje | Alembic |
| Baza danych | PostgreSQL |
| Wyszukiwanie semantyczne | pgvector |
| Workflow agentów | Kod Pythona w workerze (`app/workflows/phase_a.py`), bez LangGraph – [ADR-0009](ADR/0009-workflow-without-langgraph.md) |
| LLM | Dowolny provider z API zgodnym z OpenAI Chat Completions (SDK `openai` z `base_url`), wybierany w `.env` – [ADR-0006](ADR/0006-ai-provider-configuration.md) |
| Embeddings | Model embeddingowy przez API zgodne z OpenAI; provider może być inny niż dla czatu |
| Zadania w tle | Kolejka w PostgreSQL + kontener `worker` |
| Reverse proxy (produkcja) | Caddy z automatycznym TLS |
| Frontend | Next.js + TypeScript |
| UI | Tailwind CSS |
| Testy backendu | pytest |
| Testy frontendowe | Vitest |
| Testy E2E | Playwright |
| Konteneryzacja | Docker |
| Orkiestracja | Docker Compose (lokalnie i na VPS) |

Wersje zależności powinny być przypięte do konkretnych wersji w plikach projektu.

Nie należy automatycznie aktualizować zależności produkcyjnych przy każdym uruchomieniu.

## Architektura logiczna

System składa się z następujących komponentów:

| Komponent | Faza | Opis |
|---|---|---|
| Legal Source Connector | A | Klient ELI API Sejmu (`SejmEliProvider`) |
| Ingestion Pipeline | A | Pobieranie, wersjonowanie, hashowanie |
| Document Parser | A | HTML → jednostki redakcyjne |
| Legal Knowledge Store | A | PostgreSQL + pgvector |
| Reference Resolver | A | Ekstrakcja i rozwiązywanie odesłań |
| Definition Extractor | A | Ekstrakcja definicji legalnych |
| Analysis Workflow | A | workflow w Pythonie (ADR-0009); agenci opisani w [AGENT_DESIGN.md](AGENT_DESIGN.md) |
| Evidence Validator | A | Deterministyczna weryfikacja cytatów |
| Priority Engine | A | Deterministyczny scoring ([SCORING.md](SCORING.md)) |
| Issue Management | A | Statusy, deduplikacja, historia |
| Budget Guard | A | Limity kosztów AI |
| Job Worker | A | Wykonanie zadań w tle |
| REST API | A | FastAPI ([API_SPECIFICATION.md](API_SPECIFICATION.md)) |
| Frontend Dashboard | A | Next.js ([FRONTEND.md](FRONTEND.md)) |

## Schemat przepływu

```text
        ELI API SEJMU
              |
              v
     LEGAL SOURCE CONNECTOR
              |
              v
      INGESTION PIPELINE
              |
              v
       DOCUMENT PARSER
              |
              v
     LEGAL KNOWLEDGE STORE
              |
     +--------+---------+
     |                  |
     v                  v
REFERENCE GRAPH    DEFINITIONS + VECTOR INDEX
     |                  |
     +--------+---------+
              |
              v
   ANALYSIS WORKFLOW (szczegóły: AGENT_DESIGN.md)
              |
              v
     ISSUE STORE + SCORING
              |
              v
          REST API
              |
              v
         DASHBOARD
```

Szczegółowy przebieg analizy (węzły workflow) jest opisany wyłącznie w [AGENT_DESIGN.md](AGENT_DESIGN.md#workflow-fazy-a).

---

## Struktura repozytorium

Docelowa struktura:

```text
plaai/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   │   ├── ingestion/
│   │   │   ├── parsing/
│   │   │   ├── references/
│   │   │   ├── search/
│   │   │   └── scoring/
│   │   ├── agents/
│   │   │   ├── definitions/
│   │   │   ├── conflicts/
│   │   │   ├── references/
│   │   │   ├── gaps/
│   │   │   ├── sanctions/
│   │   │   ├── temporal/
│   │   │   └── reviewer/
│   │   ├── workflows/
│   │   ├── integrations/
│   │   │   └── legal_sources/
│   │   └── main.py
│   │
│   ├── migrations/
│   ├── scripts/              # skrypty uruchamiane w kontenerze backendu
│   │   ├── create_user.py
│   │   └── export_openapi.py
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   └── fixtures/
│   ├── pyproject.toml
│   └── Dockerfile
│
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── features/
│   │   ├── hooks/
│   │   ├── lib/
│   │   └── types/
│   ├── tests/
│   ├── package.json
│   └── Dockerfile
│
├── config/
│   ├── legal_corpus.yaml
│   ├── analysis.yaml
│   └── scoring.yaml
│
├── docs/
│   ├── SPEC.md
│   ├── ARCHITECTURE.md
│   ├── DATA_SOURCES.md
│   ├── DATA_MODEL.md
│   ├── AGENT_DESIGN.md
│   ├── SCORING.md
│   ├── API_SPECIFICATION.md
│   ├── FRONTEND.md
│   ├── QUALITY.md
│   ├── DEPLOYMENT.md
│   ├── DEVELOPMENT_RULES.md
│   ├── IMPLEMENTATION_PLAN.md
│   └── ADR/
│
├── scripts/
│   ├── backup_db.sh
│   ├── sync_legal_corpus.py
│   └── run_analysis.py
│
├── infra/
│   ├── postgres/
│   └── caddy/
│
├── tests/
│   └── e2e/
│
├── .env.example
├── .gitignore
├── docker-compose.yml
├── docker-compose.prod.yml
├── Makefile
└── README.md
```

Moduły powinny być odseparowane logicznie. Nie należy tworzyć jednego dużego pliku zawierającego całą logikę aplikacji.

---

## Docker Compose

Usługi w PoC:

| Usługa | Funkcja | Środowisko |
|---|---|---|
| postgres | Baza danych z rozszerzeniem pgvector | dev, prod |
| backend | FastAPI | dev, prod |
| worker | Zadania w tle (ten sam obraz co backend, inna komenda) | dev, prod |
| frontend | Next.js (dev: `next dev`, prod: `next start`) | dev, prod |
| caddy | Reverse proxy i TLS | prod |

Opcjonalnie po PoC: adminer, prometheus.

`docker-compose.yml` opisuje środowisko lokalne. `docker-compose.prod.yml` nadpisuje je dla VPS (zob. [DEPLOYMENT.md](DEPLOYMENT.md)).

Wszystkie usługi powinny mieć healthchecki.

Baza danych musi korzystać z trwałego wolumenu.

Sekrety nie mogą być przechowywane w repozytorium.

Minimalne wymagane zmienne:

```env
DATABASE_URL=
AI_PROVIDER=
AI_API_KEY=
AI_BASE_URL=
AI_MODEL=
APP_ENV=development
LOG_LEVEL=INFO
SESSION_SECRET=
PUBLIC_HOSTNAME=
```

Provider, klucz, adres API i model AI są ustawiane w `.env` (pełna lista w `.env.example`). Budżet i cennik modeli są w `config/analysis.yaml`.

Wartości rzeczywiste należy dostarczyć lokalnie przez `.env`.

## Zadania w tle

Analizy, synchronizacja korpusu i liczenie embeddingów działają w kontenerze `worker`. Decyzję opisuje [ADR-0004](ADR/0004-background-jobs.md).

1. Kolejka jest tabelą `job` w PostgreSQL (`id`, `type`, `payload`, `status`, `attempts`, `scheduled_at`, `started_at`, `finished_at`, `error`).
2. Worker pobiera zadania zapytaniem `SELECT ... FOR UPDATE SKIP LOCKED`.
3. Zadanie przerwane restartem workera wraca do kolejki po upływie limitu czasu.
4. W PoC działa jeden worker i jedno zadanie analizy naraz.

---

## Wymagania niefunkcjonalne

### Jakość danych

- Oryginalny tekst źródłowy musi być zachowany.
- Każda wersja musi mieć hash.
- Każdy cytat musi być weryfikowalny.
- Błędnie sparsowane dokumenty muszą być oznaczane.
- Dane historyczne nie mogą być nadpisywane.

### Bezpieczeństwo

- Klucze API wyłącznie w zmiennych środowiskowych.
- Brak sekretów w logach.
- Walidacja danych wejściowych.
- Wszystkie endpointy poza `/health` i logowaniem wymagają sesji jedynego użytkownika (zob. [API_SPECIFICATION.md](API_SPECIFICATION.md#uwierzytelnianie)).
- Ograniczenia wielkości przesyłanych dokumentów.
- Na VPS publicznie dostępne są tylko porty 80 i 443 (Caddy). Baza danych nie jest wystawiona na zewnątrz.

### Odporność

- Obsługa błędów źródeł zewnętrznych.
- Retry z ograniczonym backoffem.
- Idempotentny ingestion.
- Możliwość wznowienia analizy.
- Izolacja błędów agentów.
- Logowanie błędów i wyjątków.

### Wydajność

System powinien:
- obsługiwać korpus 20–30 ustaw;
- umożliwiać przyrostowe aktualizacje;
- unikać wielokrotnego analizowania niezmienionych jednostek;
- wykorzystywać cache dla kosztownych operacji;
- ograniczać liczbę wywołań LLM;
- stosować wyszukiwanie hybrydowe tam, gdzie jest uzasadnione.

Nie należy zakładać, że wszystkie artykuły wszystkich ustaw muszą trafiać do jednego promptu.

### Obserwowalność

Każdy przebieg analizy musi rejestrować:

- identyfikator analizy;
- czas rozpoczęcia i zakończenia;
- status;
- liczbę przetworzonych jednostek;
- liczbę wykrytych kandydatów;
- liczbę odrzuconych hipotez;
- liczbę potwierdzonych problemów;
- zużycie tokenów;
- koszt;
- błędy.
