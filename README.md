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

The general processing pipeline:

```text
Official Legal Sources
        |
        v
Legal Source Connector
        |
        v
Ingestion Pipeline
        |
        v
Document Parser
        |
        v
Legal Knowledge Store
        |
        +----------------------+
        |                      |
        v                      v
  Reference Graph         Vector Index
        |                      |
        +----------+-----------+
                   |
                   v
             Analysis Engine
                   |
       +-----------+-----------+
       |           |           |
       v           v           v
  Definitions   Conflicts    References
       |           |           |
       +-----------+-----------+
                   |
                   v
              Gap Analysis
                   |
                   v
            Sanction Analysis
                   |
                   v
            Temporal Analysis
                   |
                   v
             Legal Reviewer
                   |
                   v
            Evidence Validation
                   |
                   v
              Priority Engine
                   |
                   v
               Issue Store
                   |
                   v
              REST API
                   |
                   v
               Dashboard
```

Every finding must be traceable to its original legal sources and the exact versions used during analysis.

---

## Architecture

PLAAI uses a modular architecture with separate responsibilities for:

- Legal data ingestion.
- Document parsing.
- Legal knowledge storage.
- Reference resolution.
- AI-powered analysis.
- Evidence verification.
- Priority calculation.
- Issue management.
- REST API.
- Web frontend.

The backend is organized around domain modules rather than a single monolithic application component.

AI workflows are orchestrated using LangGraph.

---

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python 3.12+ |
| API | FastAPI |
| Data validation | Pydantic |
| ORM | SQLAlchemy 2 |
| Database migrations | Alembic |
| Database | PostgreSQL |
| Vector search | pgvector |
| AI orchestration | LangGraph |
| AI models | OpenAI API |
| Frontend | Next.js |
| Frontend language | TypeScript |
| UI styling | Tailwind CSS |
| Backend tests | pytest |
| Frontend tests | Vitest |
| E2E tests | Playwright |
| Containerization | Docker |
| Local orchestration | Docker Compose |

Dependency versions should be pinned and updated deliberately.

---

## Project Structure

The intended repository structure:

```text
polish-legal-audit-ai/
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
│   ├── tests/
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
│   ├── PROJECT_SPECIFICATION.md
│   ├── ARCHITECTURE.md
│   ├── DATA_MODEL.md
│   ├── API_SPECIFICATION.md
│   ├── AGENT_DESIGN.md
│   ├── IMPLEMENTATION_PLAN.md
│   └── ADR/
│
├── scripts/
│   ├── init_db.py
│   ├── sync_legal_corpus.py
│   └── run_analysis.py
│
├── infra/
│   └── postgres/
│
├── tests/
│   └── e2e/
│
├── .env.example
├── .gitignore
├── docker-compose.yml
├── Makefile
└── README.md
```

This represents the target structure. Components should be introduced incrementally as implementation progresses.

---

## Requirements

Before running PLAAI, make sure the following tools are installed:

- Docker Engine or Docker Desktop.
- Docker Compose v2.
- Git.
- An OpenAI API key.

For local development outside containers:

- Python 3.12 or newer.
- Node.js LTS.
- npm.

---

## Getting Started

### 1. Clone the repository

```bash
git clone <repository-url>
cd polish-legal-audit-ai
```

### 2. Configure environment variables

Create your local environment file:

```bash
cp .env.example .env
```

Configure the required values:

```env
APP_ENV=development
LOG_LEVEL=INFO

DATABASE_URL=postgresql+psycopg://plaai:plaai_dev@postgres:5432/plaai

OPENAI_API_KEY=your-api-key
OPENAI_MODEL=your-selected-model
OPENAI_EMBEDDING_MODEL=your-selected-embedding-model
```

Never commit `.env` or API credentials to Git.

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

### 7. Open the frontend

```text
http://localhost:3000
```

**Note:** These commands describe the intended development workflow. They should be considered operational only after the corresponding services and endpoints have been implemented.

---

## Configuration

### Legal Corpus

The initial corpus is configured through:

```text
config/legal_corpus.yaml
```

The initial PoC should contain approximately 20–30 Polish acts covering multiple areas of law.

The corpus must be configurable without modifying application code.

Each act should be identified using a verified official identifier, preferably ELI.

### Analysis Configuration

Analysis settings should be stored in:

```text
config/analysis.yaml
```

This includes:

- Enabled analysis types.
- Model selection.
- Batch sizes.
- Retry policies.
- Legal reference date.
- Confidence thresholds.

### Scoring Configuration

Priority scoring parameters should be stored in:

```text
config/scoring.yaml
```

This allows scoring weights and classification thresholds to be adjusted without modifying application code.

---

## Priority Scoring

Each potential legislative issue receives a priority score between 0 and 100.

| Criterion | Weight |
|---|---:|
| Legal and social impact | 25% |
| Scope of impact | 20% |
| Risk to citizens' rights | 20% |
| Legal uncertainty | 15% |
| Practical likelihood | 10% |
| Urgency | 10% |

Formula:

```python
priority_score = (
    legal_impact * 0.25
    + scope * 0.20
    + rights * 0.20
    + ambiguity * 0.15
    + likelihood * 0.10
    + urgency * 0.10
) * 10
```

Each input is evaluated on a scale from 0 to 10.

### Priority Levels

| Level | Score |
|---|---:|
| P0 – Critical | 85–100 |
| P1 – High | 70–84 |
| P2 – Medium | 40–69 |
| P3 – Low | 0–39 |

### Confidence Score

Confidence is calculated independently from priority.

It represents how strongly the available evidence supports the existence of the detected problem.

A high-priority issue with low confidence must not be presented as a confirmed legislative defect.

---

## Development Workflow

The recommended implementation order:

| Phase | Description |
|---|---|
| 1 | Infrastructure and project foundation |
| 2 | Legal source integration |
| 3 | Legal document ingestion |
| 4 | Legal document parser |
| 5 | Legal knowledge graph and references |
| 6 | Definition and conflict analysis |
| 7 | Gap and sanction analysis |
| 8 | Temporal analysis |
| 9 | Legal Reviewer |
| 10 | Priority Engine |
| 11 | Dashboard |
| 12 | Quality validation |

Each phase should produce working, tested functionality.

Avoid implementing all agents before the legal data ingestion and parsing pipeline is reliable.

---

## Testing

Run backend tests:

```bash
docker compose exec backend pytest
```

Run frontend tests:

```bash
docker compose exec frontend npm test
```

Run the complete test suite:

```bash
make test
```

The project must include:

- Unit tests.
- Integration tests.
- API tests.
- Parser fixtures.
- AI workflow tests.
- Golden Dataset tests.
- Regression tests.
- Frontend E2E tests.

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

Precision and evidence correctness are more important than the total number of generated findings.

---

## Legal Data Sources

PLAAI should prioritize official sources:

- [ELI – European Legislation Identifier](https://eli.gov.pl/)
- [ISAP – Internetowy System Aktów Prawnych](https://isap.sejm.gov.pl/)
- [Rządowe Centrum Legislacji](https://legislacja.gov.pl/)

The integration layer must verify available interfaces, document formats, historical versions, and source usage conditions.

Do not assume undocumented API endpoints or fabricate legal metadata.

All legal documents must retain their original source references.

---

## Spec-Driven Development

PLAAI is designed to be implemented using a **Spec-Driven Development (SDD)** approach.

The project specification is the primary source of truth for AI coding agents.

Before implementing any feature, an agent must:

1. Read `docs/PROJECT_SPECIFICATION.md`.
2. Read relevant architecture and module specifications.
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

Important architectural decisions should be documented in `docs/ADR/`.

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

### Milestone 1 – Foundation

- [ ] Repository structure.
- [ ] Docker Compose.
- [ ] PostgreSQL and pgvector.
- [ ] FastAPI skeleton.
- [ ] Next.js skeleton.
- [ ] Database migrations.
- [ ] Logging and health checks.

### Milestone 2 – Legal Data

- [ ] Legal source connectors.
- [ ] Initial corpus manifest.
- [ ] Act metadata ingestion.
- [ ] Legal document download.
- [ ] Historical version storage.
- [ ] SHA-256 integrity checks.

### Milestone 3 – Legal Knowledge Base

- [ ] Legal document parser.
- [ ] Structured provisions.
- [ ] Definition extraction.
- [ ] Reference extraction.
- [ ] Reference resolution.
- [ ] Vector indexing.

### Milestone 4 – AI Analysis

- [ ] Definition Analyzer.
- [ ] Conflict Detector.
- [ ] Reference Analyzer.
- [ ] Gap Analyzer.
- [ ] Sanction Analyzer.
- [ ] Temporal Analyzer.
- [ ] Legal Reviewer.

### Milestone 5 – Prioritization

- [ ] Priority Engine.
- [ ] Confidence scoring.
- [ ] Issue lifecycle.
- [ ] TOP 10 ranking.
- [ ] Evidence validation.

### Milestone 6 – User Interface

- [ ] Dashboard.
- [ ] Issue details.
- [ ] Legal act browser.
- [ ] Analysis history.
- [ ] Filtering and search.

### Milestone 7 – Quality

- [ ] Golden Dataset.
- [ ] Precision and Recall evaluation.
- [ ] Regression testing.
- [ ] Scoring calibration.
- [ ] PoC evaluation report.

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

License: To be determined.

Before publishing or distributing the project, verify the licensing and reuse conditions of all external datasets, legal documents, dependencies, and third-party services.

---

## Project Status

**Current stage:** Initial specification and architecture.

The first development milestone is to establish the local Docker Compose environment and implement the legal data ingestion pipeline.

The project should evolve incrementally, with the specification, implementation, and test suite kept in sync.

---

**Polish Legal Audit AI**  
*Making legislative inconsistencies easier to find, verify, and prioritize.*
