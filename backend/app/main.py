"""FastAPI application entry point.

Run locally (backend terminal, venv active):
    uvicorn app.main:app --reload

Routers are registered here as each phase adds them (health check in Phase 1).
"""

from fastapi import FastAPI

app = FastAPI(
    title="ContextIQ AI",
    description="Multi-document RAG knowledge assistant API.",
    version="0.1.0",
)
