# Architecture

> Planned architecture. Sections are updated as each phase is implemented and verified.

## System overview

```mermaid
flowchart LR
    U[Browser] --> FE[Next.js frontend]
    FE -->|REST + JWT| API[FastAPI]
    API --> PG[(PostgreSQL + pgvector)]
    API -->|enqueue ingestion| R[(Redis)]
    R --> W[Celery worker]
    W --> PG
    W -->|embeddings| LLM[LLM provider<br/>Ollama locally · hosted in prod]
    API -->|query embedding + generation| LLM
    API --> FS[(File storage)]
    W --> FS
```

## Backend layering

Each domain module (`auth`, `users`, `workspaces`, `documents`, `conversations`, `chat`, `search`, `citations`) follows the same split:

| File | Responsibility |
|---|---|
| `router.py` | HTTP layer: request parsing, status codes, dependency injection. No business logic. |
| `schemas.py` | Pydantic request/response models: the API contract. |
| `models.py` | SQLAlchemy ORM models. |
| `service.py` | Business logic and authorization checks; callable from routers and workers. |

Shared code lives in `core/` (settings, security, logging, errors), `database/` (engine, session, base model), `workers/` (Celery app and tasks), and `rag/` (the retrieval-augmented generation pipeline).

## Ingestion flow (planned)

Upload → validate type/size → store file → `documents` row with status `uploaded` → Celery task → `processing` → extract → clean → chunk → embed → store chunks → `completed` (or `failed` with an error message).

## Question-answering flow (planned)

Question → authorize workspace access → query embedding → retrieve top-K chunks filtered by workspace → select context → build prompt (documents marked as untrusted data) → LLM → validate cited chunk IDs against retrieved set → store message + citations → response.

## Authorization model

Every query that touches documents, chunks, conversations or messages is filtered by a workspace the current user is a member of. That check happens in the service layer and in the retrieval SQL itself, so a guessed ID never returns another user's data.
