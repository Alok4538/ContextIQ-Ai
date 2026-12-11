"""Dependency checks for the readiness endpoint.

Each check is a zero-argument callable that returns on success and raises on failure.
A `HealthCheckError` carries a message that is safe to show to clients; any other
exception is logged in full but reported only by its type, so connection strings,
hostnames or credentials in driver error messages never reach the response.
"""

import logging
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import httpx
import redis
from sqlalchemy import Engine, text

from app.core.config import Settings
from app.health.schemas import ComponentStatus, ReadinessResponse

logger = logging.getLogger(__name__)

HealthCheck = Callable[[], None]

CHECK_TIMEOUT_SECONDS = 3.0


class HealthCheckError(Exception):
    """A dependency is reachable but not usable; the message is shown to clients."""


def check_database(engine: Engine, expected_revision: str | None, expected_dimensions: int) -> None:
    """The database is reachable, has pgvector, is migrated to the code's newest revision,
    and its embedding column matches EMBEDDING_DIMENSIONS.

    A dimension mismatch would otherwise surface only when the first document is ingested.
    """
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
        version = conn.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one_or_none()
        if version is None:
            raise HealthCheckError("pgvector extension is not installed in the database")

        has_version_table = conn.execute(
            text("SELECT to_regclass('public.alembic_version') IS NOT NULL")
        ).scalar_one()
        revision = (
            conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
            if has_version_table
            else None
        )
        if revision != expected_revision:
            raise HealthCheckError(
                f"database schema is at revision {revision or 'none'}, expected "
                f"{expected_revision}; run `alembic upgrade head`"
            )

        # For a pgvector column, atttypmod holds the declared dimension.
        dimensions = conn.execute(
            text(
                "SELECT atttypmod FROM pg_attribute "
                "WHERE attrelid = 'public.document_chunks'::regclass AND attname = 'embedding'"
            )
        ).scalar_one()
    if dimensions != expected_dimensions:
        raise HealthCheckError(
            f"embedding column has {dimensions} dimensions but EMBEDDING_DIMENSIONS is "
            f"{expected_dimensions}; the embedding model changed without a migration"
        )


def check_redis(redis_url: str) -> None:
    client = redis.Redis.from_url(
        redis_url,
        socket_connect_timeout=CHECK_TIMEOUT_SECONDS,
        socket_timeout=CHECK_TIMEOUT_SECONDS,
    )
    try:
        client.ping()
    finally:
        client.close()


def model_available(model: str, available_ids: set[str]) -> bool:
    """Match a configured model name against a provider's model list.

    Ollama reports untagged models with an implicit ":latest" tag
    (e.g. "nomic-embed-text" is listed as "nomic-embed-text:latest").
    """
    return model in available_ids or f"{model}:latest" in available_ids


@lru_cache
def get_http_client() -> httpx.Client:
    """One shared client: creating an httpx.Client costs ~0.5 s on Windows
    (TLS certificate loading), while a request on a reused client takes ~40 ms."""
    return httpx.Client(timeout=CHECK_TIMEOUT_SECONDS)


def check_llm(settings: Settings, client: httpx.Client | None = None) -> None:
    headers = {}
    api_key = settings.llm_api_key.get_secret_value()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    response = (client or get_http_client()).get(f"{settings.llm_base_url}/models", headers=headers)
    response.raise_for_status()
    available = {item["id"] for item in response.json().get("data", [])}
    missing = [
        model
        for model in (settings.chat_model, settings.embedding_model)
        if not model_available(model, available)
    ]
    if missing:
        raise HealthCheckError(f"model(s) not available from LLM provider: {', '.join(missing)}")


def _run_check(name: str, check: HealthCheck) -> ComponentStatus:
    started = time.perf_counter()
    detail: str | None = None
    try:
        check()
        status = "ok"
    except HealthCheckError as exc:
        status, detail = "error", str(exc)
        logger.warning("health check %s failed: %s", name, exc)
    except Exception as exc:  # any failure must become a status, not a 500
        status, detail = "error", f"unreachable ({type(exc).__name__})"
        logger.warning("health check %s failed", name, exc_info=True)
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    return ComponentStatus(status=status, latency_ms=latency_ms, detail=detail)


def run_readiness_checks(checks: Mapping[str, HealthCheck]) -> ReadinessResponse:
    """Run all checks in parallel, so total time is bounded by the slowest one."""
    with ThreadPoolExecutor(max_workers=max(len(checks), 1)) as pool:
        futures = {name: pool.submit(_run_check, name, check) for name, check in checks.items()}
        results = {name: future.result() for name, future in futures.items()}
    overall = "ok" if all(r.status == "ok" for r in results.values()) else "degraded"
    return ReadinessResponse(status=overall, checks=results)
