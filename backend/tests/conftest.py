"""Shared test fixtures.

Test settings are set as environment variables before the app is imported. Environment
variables take precedence over backend/.env, so tests never use real local secrets.
"""

import os
from collections.abc import Callable, Iterator

import pytest
from alembic import command
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

TEST_ENV = {
    "ENVIRONMENT": "test",
    "LOG_LEVEL": "WARNING",
    "CORS_ORIGINS": "http://localhost:3000",
    "DATABASE_URL": "postgresql+psycopg://test:test@localhost:5432/test",
    "REDIS_URL": "redis://localhost:6379/15",
    "JWT_SECRET_KEY": "test-secret-key-that-is-long-enough-0123456789",
    "LLM_BASE_URL": "http://llm.test/v1",
    "LLM_API_KEY": "",
    "CHAT_MODEL": "test-chat",
    "EMBEDDING_MODEL": "test-embed",
    "EMBEDDING_DIMENSIONS": "768",
}
os.environ.update(TEST_ENV)

from app.core.config import BACKEND_DIR, get_settings  # noqa: E402  (must follow env setup)
from app.database.migrations import alembic_config  # noqa: E402
from app.database.session import get_db  # noqa: E402
from app.health.router import get_health_checks  # noqa: E402
from app.health.service import HealthCheck  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_settings() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def make_client() -> Iterator[Callable[[dict[str, HealthCheck] | None], TestClient]]:
    """Build a TestClient, optionally replacing the readiness checks."""
    clients: list[TestClient] = []

    def _make(checks: dict[str, HealthCheck] | None = None) -> TestClient:
        app = create_app()
        if checks is not None:
            app.dependency_overrides[get_health_checks] = lambda: checks
        client = TestClient(app)
        clients.append(client)
        return client

    yield _make
    for client in clients:
        client.close()


# --- Database integration tests ---------------------------------------------------------
#
# Tests that use `db` run against a real PostgreSQL + pgvector database, because the schema's
# guarantees (constraints, cascades, generated columns, vector search) live in the database.
# The database is named by TEST_DATABASE_URL (environment or backend/.env); its name must end
# in "_test", and it is dropped and recreated from the migrations on every run.


def _test_database_url() -> str | None:
    return os.environ.get("TEST_DATABASE_URL") or dotenv_values(BACKEND_DIR / ".env").get(
        "TEST_DATABASE_URL"
    )


def _recreate_database(url: str) -> None:
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{target.database}" WITH (FORCE)'))
            conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    finally:
        admin.dispose()


def run_migrations(engine: Engine, revision: str, *, upgrade: bool = True) -> None:
    config = alembic_config()
    config.attributes["configure_logger"] = False  # keep pytest's log capture intact
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        if upgrade:
            command.upgrade(config, revision)
        else:
            command.downgrade(config, revision)


@pytest.fixture(scope="session")
def db_engine() -> Iterator[Engine]:
    url = _test_database_url()
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set (see backend/.env.example)")
    database = make_url(url).database or ""
    if not database.endswith("_test"):
        pytest.fail(f"refusing to use database {database!r}: its name must end in '_test'")
    try:
        _recreate_database(url)
    except OperationalError as exc:
        pytest.skip(f"test database server unreachable ({type(exc).__name__}); is Docker up?")

    engine = create_engine(url)
    # Exercise the full migration path, including downgrade, before any test runs.
    run_migrations(engine, "head")
    run_migrations(engine, "base", upgrade=False)
    run_migrations(engine, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db(db_engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back after the test, so tests never see each other's
    rows. session.commit()/rollback() inside a test act on a savepoint."""
    with db_engine.connect() as conn:
        outer = conn.begin()
        session = Session(bind=conn, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            outer.rollback()


@pytest.fixture
def api(db: Session) -> Iterator[TestClient]:
    """A TestClient whose requests use the test's rolled-back session."""
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as client:
        yield client
