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

### Implemented foundations (Phase 1)

- **Settings** (`core/config.py`): every setting is typed and validated at startup. A missing JWT secret, a non-psycopg database URL or a chunk overlap that isn't smaller than the chunk size stops the app with a clear message. Secrets are `SecretStr`, so they never appear in logs or `repr`.
- **Database** (`database/session.py`): the engine is created lazily, with `pool_pre_ping` and a 3 s connect timeout. A request-scoped session comes from the `get_db` dependency (sync sessions, ADR-006).
- **Health** (`health/`): liveness and readiness endpoints (ADR-007).
- **CORS**: only the origins in `CORS_ORIGINS`; no cookie credentials, because auth uses Bearer tokens.

### Frontend data access

Components never call `fetch` directly. `services/api-client.ts` wraps it and converts network failures and error responses into a typed `ApiError`. One typed function per endpoint (for example `services/health.ts`) is the only code that knows API paths, and response types in `types/` mirror the backend's Pydantic schemas.

### Data layer (Phase 2)

- **Models** live in each domain's `models.py`. `database/base.py` holds the declarative base, a constraint naming convention and the ID/timestamp mixins, and `database/models.py` imports every model for Alembic.
- **Migrations** (`backend/migrations/`) are the only way the schema changes. `env.py` reads `DATABASE_URL` from the app settings, so credentials live in one place.
- **Database-enforced invariants:** workspace consistency of chunks (ADR-008), one owner per workspace, valid statuses and roles, no duplicate uploads per workspace. See [database-schema.md](database-schema.md).
- **Readiness** also verifies that the schema is at the newest migration and that the embedding column matches `EMBEDDING_DIMENSIONS`.

### Authentication (Phase 3)

- `core/security.py`: Argon2 hashing (pwdlib) and JWT creation and validation. Decoding pins the algorithm and requires `sub`, `iat`, `exp` and `type`, so `alg: none`, algorithm-switching and tokens without an expiry are rejected.
- `auth/dependencies.py`: `CurrentUser`, the dependency every protected endpoint declares. It reloads the user on each request, so deleting or disabling an account cuts off access immediately, even with an unexpired token.
- Login doesn't reveal whether an email is registered: one error message, and a dummy Argon2 check for unknown emails, so both failures take the same time. When hashing parameters change, a user's hash is upgraded at their next login.
- Rate limiting of login and register is part of Phase 15.

## Ingestion flow (planned)

Upload → validate type/size → store file → `documents` row with status `uploaded` → Celery task → `processing` → extract → clean → chunk → embed → store chunks → `completed` (or `failed` with an error message).

## Question-answering flow (planned)

Question → authorize workspace access → query embedding → retrieve top-K chunks filtered by workspace → select context → build prompt (documents marked as untrusted data) → LLM → validate cited chunk IDs against retrieved set → store message + citations → response.

## Authorization model

Every query that touches documents, chunks, conversations or messages is filtered by a workspace the current user is a member of. That check happens in the service layer and in the retrieval SQL itself, so a guessed ID never returns another user's data.
