"""Test setup: a dedicated PostgreSQL database migrated with Alembic.

Set TEST_DATABASE_URL to a PostgreSQL database with the pgvector extension available, e.g.
postgresql+psycopg://plaai:plaai@localhost:5433/plaai_test (see Makefile `test`).
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://plaai:plaai@localhost:5433/plaai_test"
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("SESSION_SECRET", "test-secret-" + "x" * 32)
os.environ.setdefault("APP_ENV", "test")

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.api.deps import get_login_rate_limiter  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.session import get_engine, get_sessionmaker  # noqa: E402
from app.models.user import User  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_PASSWORD = "correct horse battery staple"


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> Iterator[None]:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_tables() -> Iterator[None]:
    yield
    with get_engine().begin() as conn:
        conn.execute(
            text(
                "TRUNCATE job, app_user, legal_act, legal_issue, analysis_run, ai_call, "
                "text_embedding CASCADE"
            )
        )
    get_login_rate_limiter.cache_clear()


@pytest.fixture
def db() -> Iterator[Session]:
    with get_sessionmaker()() as session:
        yield session


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def user(db: Session) -> User:
    account = User(username="owner", password_hash=hash_password(TEST_PASSWORD))
    db.add(account)
    db.commit()
    return account


@pytest.fixture
def logged_in(client: TestClient, user: User) -> TestClient:
    response = client.post(
        "/api/v1/auth/login", json={"username": "owner", "password": TEST_PASSWORD}
    )
    assert response.status_code == 200
    return client
