# Polish Legal Audit AI (PLAAI)

**AI-powered platform for detecting potential legislative inconsistencies in Polish law.**

PLAAI (Polish Legal Audit AI) is an experimental, multi-agent system designed to analyze Polish legislation and identify potential legislative defects, inconsistencies, ambiguities, and gaps.

The system uses specialized AI agents to analyze legal provisions, compare definitions, detect conflicting regulations, validate legal references, and identify potential problems in legislative procedures.

Its primary goal is to help researchers, lawyers, and legislative analysts identify the most important issues requiring further investigation.

> **Important:** PLAAI is an analytical and research tool. It does not provide binding legal opinions and does not replace professional legal analysis. AI-generated findings are hypotheses that require verification.

---

## Table of Contents

- [Project Goals](#project-goals)
- [Key Features](#key-features)
- [How It Works](#how-it-works)
- [Architecture](#architecture)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Requirements](#requirements)
- [Getting Started](#getting-started)
- [Configuration](#configuration)
- [Development Workflow](#development-workflow)
- [Testing](#testing)
- [Deployment](#deployment)
- [Legal Data Sources](#legal-data-sources)
- [Spec-Driven Development](#spec-driven-development)
- [Roadmap](#roadmap)
- [Limitations](#limitations)
- [License](#license)

---

## Project Goals

The Polish legal system consists of thousands of interconnected legal acts, frequently amended over time.

Identifying inconsistencies across these regulations requires analyzing:

- Legal definitions and terminology.
- Relationships between legal provisions.
- General and specific regulations.
- Cross-references between acts.
- Historical versions of legislation.
- Legal consequences and sanctions.
- Transitional and final provisions.

PLAAI aims to automate parts of this analysis using AI-assisted workflows and structured legal data.

### Primary Objective: TOP 10 Legislative Issues

The main dashboard will display a dynamically generated ranking of the **10 most important potential legislative problems**.

Each finding will include:

- Description of the potential issue.
- Affected legal acts and provisions.
- Original legal text and citations.
- Supporting arguments.
- Counterarguments and alternative interpretations.
- Potential legal and social consequences.
- Priority score.
- Confidence score.
- Suggested legislative improvements.

The ranking will prioritize problems based on their potential impact rather than simply the number of occurrences detected by AI.

---

## Key Features

### 1. Legislative Ingestion

- Download legal acts from official sources.
- Store act metadata and original content.
- Preserve historical versions.
- Detect changes between versions.
- Calculate SHA-256 content hashes.

### 2. Legal Document Parsing

- Parse the structure of legal documents.
- Recognize articles, paragraphs, points, and subpoints.
- Preserve original text.
- Build relationships between legal provisions.
- Report parsing quality and potential errors.

### 3. Definition Analysis

Identify potentially inconsistent legal definitions of the same terms across different acts.

The system must distinguish between genuine inconsistencies and definitions that intentionally apply to different regulatory contexts.

### 4. Conflict Detection

Identify potentially conflicting legal norms.

The analysis should consider:

- General versus specific provisions.
- Temporal relationships between regulations.
- Exceptions and exclusions.
- Different scopes of application.
- Potential interpretative conflicts.

### 5. Legal Reference Analysis

Detect:

- References to non-existing provisions.
- Potentially outdated references.
- Ambiguous references.
- References affected by legislative amendments.

### 6. Legal Gap Analysis

Identify potentially incomplete regulations, missing procedural elements, and situations that may not be adequately covered by existing provisions.

A missing provision must not automatically be interpreted as a legal gap.

### 7. Sanction Analysis

Analyze relationships between:

- Legal obligations.
- Prohibited actions.
- Conditions of liability.
- Exceptions.
- Sanctions and penalties.

### 8. Temporal Analysis

Analyze historical and current versions of legal acts.

Every analysis must use an explicitly defined legal reference date (`legal_as_of`).

### 9. Legal Review

A dedicated reviewer agent attempts to disprove detected issues.

It searches for:

- Exceptions.
- Special regulations.
- Alternative interpretations.
- Transitional provisions.
- Relevant definitions.
- Supporting or opposing legal arguments.

### 10. Priority Ranking

A deterministic scoring engine calculates the final priority score.

AI agents provide assessments and explanations, but the final mathematical calculation is performed by application code.

---

## How It Works

The processing pipeline:

```text
ELI API (Sejm) -> Ingestion -> Parser -> Legal Knowledge Store
    -> Reference graph + Definitions + Vector index
    -> Analysis workflow (candidate selection -> LLM assessment
       -> quote validation -> Legal Reviewer -> scoring)
    -> Issue store -> REST API -> Dashboard (TOP 10)
```

The detailed workflow is defined in [docs/AGENT_DESIGN.md](docs/AGENT_DESIGN.md#workflow-fazy-a), and the component overview in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Every finding must be traceable to its original legal sources and the exact versions used during analysis.

---

## Architecture

PLAAI uses a modular architecture with separate responsibilities for legal data ingestion, document parsing, legal knowledge storage, reference resolution, AI-powered analysis, evidence verification, priority calculation, issue management, a REST API and a web frontend.

Long-running work (corpus sync, analyses, embeddings) runs in a background `worker` container using a PostgreSQL-backed job queue. AI workflows are plain Python code in the worker (docs/ADR/0009).

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| Database | PostgreSQL with pgvector |
| Background jobs | PostgreSQL job queue + `worker` container |
| AI orchestration | Plain Python workflow (ADR-0009) |
| AI models | Any OpenAI-compatible API (OpenAI, DeepSeek, Gemini, …), selected in `.env` |
| Frontend | Next.js, TypeScript, Tailwind CSS |
| Tests | pytest, Vitest, Playwright |
| Deployment | Docker Compose, Caddy (TLS) on a private VPS |

Dependency versions should be pinned and updated deliberately.

---

## Project Structure

The target repository structure is defined in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#struktura-repozytorium). Components are introduced incrementally as implementation progresses.

---

## Requirements

Before running PLAAI, make sure the following tools are installed:

- Docker Engine or Docker Desktop.
- Docker Compose v2.
- Git.
- An API key for an OpenAI-compatible AI provider (needed from milestone M3).

For local development outside containers:

- Python 3.12 or newer.
- Node.js LTS.
- npm.

---

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/grzes71/plaai.git
cd plaai
```

### 2. Configure environment variables

Create your local environment file and generate a session secret:

```bash
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # paste as SESSION_SECRET
```

Configure the required values:

```env
APP_ENV=development
LOG_LEVEL=INFO

DATABASE_URL=postgresql+psycopg://plaai:plaai_dev@postgres:5432/plaai

AI_PROVIDER=deepseek
AI_API_KEY=your-api-key
AI_BASE_URL=https://api.deepseek.com
AI_MODEL=deepseek-flash
SESSION_SECRET=long-random-string
PUBLIC_HOSTNAME=localhost
```

Never commit `.env` or API credentials to Git. The AI provider, endpoint and model are set in `.env` (see `.env.example` and [ADR-0006](docs/ADR/0006-ai-provider-configuration.md)); the cost budget and model prices are in `config/analysis.yaml`.

### 3. Start the environment

```bash
docker compose up --build -d
```

### 4. Check service status

```bash
docker compose ps
```

### 5. Check backend health

Once implemented, the backend health endpoint should be available at:

```text
http://localhost:8000/health
```

### 6. Open API documentation

```text
http://localhost:8000/docs
```

### 7. Create the user account

```bash
make user   # docker compose exec backend python scripts/create_user.py
```

### 8. Open the frontend

```text
http://localhost:3000
```

As of milestone M1 the stack runs end to end: login, an empty dashboard, the health check and the background job queue. Legal data and analyses arrive in milestones M2 and M3 ([docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md)).

---

## Configuration

### Legal Corpus

The initial corpus is configured through:

```text
config/legal_corpus.yaml
```

The initial PoC should contain approximately 20–30 Polish acts covering multiple areas of law. The manifest contains a proposed list; Phase A uses the 6 acts marked `priority: 1`.

The corpus must be configurable without modifying application code.

Each act should be identified using a verified official identifier, preferably ELI.

### Analysis Configuration

Analysis settings should be stored in:

```text
config/analysis.yaml
```

This includes:

- Enabled analysis types.
- Model prices per `<AI_PROVIDER>/<model>` (used by the budget guard).
- Cost budget (default: 10 USD per month, plus a per-run limit).
- Batch sizes.
- Retry policies.
- Legal reference date.
- Confidence thresholds.

### Scoring Configuration

Priority scoring parameters should be stored in:

```text
config/scoring.yaml
```

This includes scoring weights, the 0–10 rubrics, Confidence Score components and the TOP 10 thresholds, so they can be adjusted without modifying application code.

---

## Priority Scoring

Each potential legislative issue receives a **Priority Score** (0–100) computed by deterministic code from six criteria rated 0–10 by an AI agent against fixed rubrics, and an independent **Confidence Score** (0–100) computed from the reviewer outcome and evidence quality.

| Level | Score |
|---|---:|
| P0 – Critical | 85–100 |
| P1 – High | 70–84 |
| P2 – Medium | 40–69 |
| P3 – Low | 0–39 |

A high-priority issue with low confidence must not be presented as a confirmed legislative defect; it goes to a separate "needs verification" section.

Weights, rubrics, the confidence formula and the ranking rules are defined in [docs/SCORING.md](docs/SCORING.md).

---

## Development Workflow

The PoC is built in two phases:

- **Phase A** – a thin end-to-end slice: ingestion from the Sejm ELI API, parsing, references and definitions, two analyses (`BROKEN_REFERENCE`, `DEFINITION_INCONSISTENCY`), Legal Reviewer, scoring, dashboard, login and VPS deployment.
- **Phase B** – conflict, gap, sanction and temporal analyses on the full 20–30 act corpus.

The stage-by-stage plan is defined in [docs/SPEC.md](docs/SPEC.md#plan-implementacji). Each stage should produce working, tested functionality.

Avoid implementing analysis agents before the legal data ingestion and parsing pipeline is reliable.

---

## Testing

Backend tests need a PostgreSQL database with pgvector; `make test-backend` starts a throwaway one in Docker on port 5433. Requires [uv](https://docs.astral.sh/uv/) and Node.js.

```bash
make test           # backend (pytest) and frontend (Vitest) unit and integration tests
make lint           # ruff, mypy, eslint, tsc
make test-e2e       # Playwright against a running stack (make up, make user first);
                    # set PLAAI_E2E_PASSWORD to the user's password
make api-types      # regenerate backend/openapi.json and frontend API types after API changes
```

GitHub Actions runs the same linters, type checks and tests on every pull request (`.github/workflows/ci.yml`).

The project must include:

- Unit tests.
- Integration tests.
- API tests.
- Parser fixtures.
- AI workflow tests.
- Golden Dataset tests.
- Regression tests.
- Frontend E2E tests.

LLM and legal-source calls are replaced with recorded fixtures in automated tests. Golden Dataset regression runs use the real AI provider API, count against the budget and are started manually.

### Golden Dataset

A curated dataset of legal examples should be used to evaluate the quality of the system.

It should include:

- Known legislative inconsistencies.
- Different definitions of the same terms.
- Apparent but non-existing legal conflicts.
- Outdated legal references.
- Problems clarified by judicial interpretation.
- Issues fixed by legislative amendments.
- Correct legal provisions that must not be flagged.

Precision and evidence correctness are more important than the total number of generated findings. The dataset format is defined in [docs/QUALITY.md](docs/QUALITY.md).

---

## Deployment

PLAAI runs on a private VPS for a single user, with Docker Compose behind the server's shared Caddy (automatic TLS) and in-app login. The design is described in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

### First deployment

Requirements: Docker with Compose v2, the shared Caddy stack in `/opt/stacks/caddy` (network `caddy_default`) and a DNS `A` record for `plaai.v-app.pl`.

```bash
# 1. Code and configuration
git clone https://github.com/grzes71/plaai.git /opt/stacks/plaai
cd /opt/stacks/plaai
install -m 600 .env.example .env
```

Edit `.env` and set `APP_ENV=production`, `PUBLIC_HOSTNAME=plaai.v-app.pl`, `COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml`, and random values for `POSTGRES_PASSWORD` (`openssl rand -hex 24`; letters and digits only, it is part of a URL) and `SESSION_SECRET` (`openssl rand -hex 32`). The `AI_*` values are needed from milestone M3.

```bash
# 2. Application
sudo docker compose up -d --build --wait

# 3. Caddy: add the site, validate, reload without downtime for the other sites
cp -p /opt/stacks/caddy/Caddyfile /opt/stacks/caddy/Caddyfile.bak
(echo; cat deploy/caddy/plaai.caddy) >> /opt/stacks/caddy/Caddyfile
sudo docker exec caddy caddy validate --config /etc/caddy/Caddyfile
sudo docker exec caddy caddy reload --config /etc/caddy/Caddyfile

# 4. User account (asks for a username and a password)
sudo docker compose exec backend python scripts/create_user.py

# 5. Daily backup at 03:00
sudo install -m 644 -o root -g root deploy/cron/plaai-backup /etc/cron.d/plaai-backup
sudo scripts/backup_db.sh
```

Check: `curl https://plaai.v-app.pl/health` returns `{"status":"ok"}`.

### Update

```bash
cd /opt/stacks/plaai && git pull && sudo docker compose up -d --build --wait
```

Migrations run when the backend starts. If `deploy/caddy/plaai.caddy` changed, update the block in the shared `Caddyfile` and reload Caddy.

### Restoring a backup

Backups are in `/var/backups/plaai/daily` and `/var/backups/plaai/weekly`. Restoring replaces the current database, so take a fresh backup first.

```bash
cd /opt/stacks/plaai
sudo scripts/backup_db.sh
sudo docker compose stop backend worker
sudo docker compose exec -T postgres sh -c 'dropdb -U "$POSTGRES_USER" --force "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
sudo cat /var/backups/plaai/daily/plaai-YYYYMMDD-HHMMSS.dump | sudo docker compose exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --exit-on-error'
sudo docker compose up -d --wait
```

---

## Legal Data Sources

The PoC uses a single source: the public [ELI API of the Polish Sejm](https://api.sejm.gov.pl/eli.html) (`https://api.sejm.gov.pl/eli`), which provides act metadata, HTML and PDF text, act structure and links between acts. See [ADR-0001](docs/ADR/0001-legal-data-source.md).

[ISAP](https://isap.sejm.gov.pl/) and the [Government Legislation Centre](https://legislacja.gov.pl/) are possible extensions after the PoC. [eli.gov.pl](https://eli.gov.pl/) provides persistent identifiers and links.

The integration layer must verify available interfaces, document formats, historical versions, and source usage conditions. Do not assume undocumented API endpoints or fabricate legal metadata.

All legal documents must retain their original source references.

---

## Spec-Driven Development

PLAAI is designed to be implemented using a **Spec-Driven Development (SDD)** approach.

The project specification is the primary source of truth for AI coding agents.

Before implementing any feature, an agent must:

1. Read [docs/SPEC.md](docs/SPEC.md).
2. Read the topic documents relevant to the task (listed in the documentation map in `docs/SPEC.md`).
3. Inspect the existing implementation.
4. Identify requirements and acceptance criteria.
5. Implement a small, isolated change.
6. Add or update tests.
7. Run relevant tests.
8. Update documentation.
9. Report implementation status and known limitations.

### Development Rules

AI agents must not:

- Invent legal source identifiers.
- Generate fabricated legal quotations.
- Present mock data as real legal findings.
- Replace real integrations with mocks without explicit indication.
- Ignore historical versions.
- Treat different legal definitions as automatic contradictions.
- Mark unverified hypotheses as confirmed.
- Silently change architectural decisions.

Important architectural decisions should be documented in [docs/ADR/](docs/ADR/). Full rules: [docs/DEVELOPMENT_RULES.md](docs/DEVELOPMENT_RULES.md).

### Definition of Done

A feature is complete only when:

- Its requirements are implemented.
- Acceptance criteria are satisfied.
- Tests pass.
- Error handling is implemented.
- Documentation is updated.
- No unimplemented behavior is presented as functional.

---

## Roadmap

The roadmap follows the stages in [docs/SPEC.md](docs/SPEC.md#plan-implementacji).

### Phase A

- [ ] 1. Foundation – repository, Docker Compose (dev and prod), PostgreSQL + pgvector, FastAPI, Next.js, migrations, login, health checks.
- [ ] 2. Legal data – Sejm ELI API client, verified corpus manifest, versions, SHA-256, idempotent import.
- [ ] 3. Parser – HTML parsing, provision hierarchy, stable provision IDs, parsing quality report.
- [ ] 4. Knowledge base – references and resolution, legal definitions, embeddings, hybrid search.
- [ ] 5. Phase A analyses – Reference Analyzer, Definition Analyzer, Legal Reviewer, quote validation, budget guard.
- [ ] 6. Scoring – Priority Engine, Confidence Score, statuses, deduplication, TOP 10.
- [ ] 7. Dashboard – TOP 10, issue details, act browser, analysis history, filters.
- [ ] 8. Phase A validation – Golden Dataset, Precision/Recall, quality report.

### Phase B

- [ ] 9. Conflict, Gap, Sanction and Temporal analyses on the full corpus.
- [ ] 10. Final validation – extended Golden Dataset, regression, scoring calibration, PoC report.

---

## Limitations

PLAAI is an experimental system.

Its results depend on:

- The completeness of the legal corpus.
- The accuracy of document parsing.
- The quality of legal source metadata.
- The capabilities and limitations of the selected language models.
- The completeness of the available legal context.
- The quality of human verification.

A detected issue does not necessarily mean that the law contains a legislative defect.

A lack of detected issues does not prove that the analyzed legislation is correct.

The system must communicate these limitations clearly to its users.

---

## License

Code is released under the [MIT License](LICENSE).

Before publishing or distributing the project, verify the licensing and reuse conditions of all external datasets, legal documents, dependencies, and third-party services.

---

## Project Status

**Current stage:** Initial specification and architecture.

The specification is split into topic documents in [docs/](docs/SPEC.md). The first development milestone is the foundation (stage 1): local and VPS Docker Compose environment with login, followed by the legal data ingestion pipeline.

The project should evolve incrementally, with the specification, implementation, and test suite kept in sync.

---

**Polish Legal Audit AI**  
*Making legislative inconsistencies easier to find, verify, and prioritize.*
