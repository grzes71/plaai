# PLAAI – common tasks. Run `make help` for a list.

COMPOSE := docker compose
TEST_DB_CONTAINER := plaai-testdb
TEST_DATABASE_URL := postgresql+psycopg://plaai:plaai@localhost:5433/plaai_test

.PHONY: help up down logs ps migrate user test test-backend test-frontend test-e2e lint testdb api-types

help: ## Show available targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

up: ## Build and start all services
	$(COMPOSE) up --build -d

down: ## Stop all services
	$(COMPOSE) down

logs: ## Follow service logs
	$(COMPOSE) logs -f

ps: ## Show service status
	$(COMPOSE) ps

migrate: ## Apply database migrations
	$(COMPOSE) exec backend alembic upgrade head

user: ## Create the single user account
	$(COMPOSE) exec backend python scripts/create_user.py

testdb: ## Start a throwaway PostgreSQL + pgvector for backend tests (port 5433)
	@docker inspect $(TEST_DB_CONTAINER) >/dev/null 2>&1 || \
		docker run -d --name $(TEST_DB_CONTAINER) -e POSTGRES_USER=plaai -e POSTGRES_PASSWORD=plaai \
		-e POSTGRES_DB=plaai_test -p 5433:5432 pgvector/pgvector:pg17 >/dev/null
	@until docker exec $(TEST_DB_CONTAINER) pg_isready -U plaai >/dev/null 2>&1; do sleep 1; done

test-backend: testdb ## Run backend tests
	cd backend && TEST_DATABASE_URL=$(TEST_DATABASE_URL) uv run pytest

test-frontend: ## Run frontend unit tests
	cd frontend && npm test

test-e2e: ## Run Playwright tests against the running stack (make up, make user first)
	cd frontend && npm run test:e2e

test: test-backend test-frontend ## Run backend and frontend tests

lint: ## Lint and type-check backend and frontend
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app
	cd frontend && npm run lint && npm run typecheck

api-types: ## Regenerate backend/openapi.json and frontend API types
	cd backend && uv run python scripts/export_openapi.py
	cd frontend && npm run gen:api
