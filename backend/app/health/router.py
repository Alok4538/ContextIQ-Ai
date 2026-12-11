"""Health endpoints.

- GET /health        liveness: the process is up. Never touches dependencies, so a
                     hosting platform won't restart the API just because the LLM is down.
- GET /health/ready  readiness: database (+ pgvector, migrated schema), Redis and the
                     LLM provider are usable. Returns 503 with per-component detail
                     when any is not.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app import __version__
from app.core.config import Settings, get_settings
from app.database.migrations import head_revision
from app.database.session import get_engine
from app.health.schemas import LivenessResponse, ReadinessResponse
from app.health.service import (
    HealthCheck,
    check_database,
    check_llm,
    check_redis,
    run_readiness_checks,
)

router = APIRouter(prefix="/health", tags=["health"])

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_health_checks(settings: SettingsDep) -> dict[str, HealthCheck]:
    """The checks to run; overridden in tests to avoid real network calls."""
    return {
        "database": lambda: check_database(
            get_engine(), head_revision(), settings.embedding_dimensions
        ),
        "redis": lambda: check_redis(settings.redis_url),
        "llm": lambda: check_llm(settings),
    }


@router.get("", response_model=LivenessResponse)
def liveness(settings: SettingsDep) -> LivenessResponse:
    return LivenessResponse(
        status="ok",
        service="contextiq-api",
        version=__version__,
        environment=settings.environment,
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
def readiness(
    response: Response,
    checks: Annotated[dict[str, HealthCheck], Depends(get_health_checks)],
) -> ReadinessResponse:
    result = run_readiness_checks(checks)
    if result.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
