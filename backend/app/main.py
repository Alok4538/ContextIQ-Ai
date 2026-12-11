"""FastAPI application entry point.

Run locally (backend terminal, venv active):
    uvicorn app.main:app --reload
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.auth.router import router as auth_router
from app.core.config import API_V1_PREFIX, get_settings
from app.core.logging import configure_logging
from app.health.router import router as health_router
from app.users.router import router as users_router

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="ContextIQ AI",
        description="Multi-document RAG knowledge assistant API.",
        version=__version__,
    )

    # Auth uses a Bearer token header, not cookies, so credentials mode stays off.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    app.include_router(health_router, prefix=API_V1_PREFIX)
    app.include_router(auth_router, prefix=API_V1_PREFIX)
    app.include_router(users_router, prefix=API_V1_PREFIX)

    logger.info("ContextIQ API %s starting (environment=%s)", __version__, settings.environment)
    return app


app = create_app()
