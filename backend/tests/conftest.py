"""Shared test fixtures.

Test settings are set as environment variables before the app is imported. Environment
variables take precedence over backend/.env, so tests never use real local secrets.
"""

import os
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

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

from app.core.config import get_settings  # noqa: E402  (must follow the env setup)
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
