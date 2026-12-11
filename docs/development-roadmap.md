# Development Roadmap

Statuses: Pending · In Progress · Blocked · Testing · Completed

| Phase | Description | Status |
|---|---|---|
| 0 | Initial folder structure | Completed |
| 1 | Environment setup | Completed |
| 2 | Database design | Completed |
| 3 | Authentication | Completed |
| 4 | Workspace management | Pending |
| 5 | Document ingestion | Pending |
| 6 | Chunking and embeddings | Pending |
| 7 | Semantic search | Pending |
| 8 | RAG generation | Pending |
| 9 | Chat history | Pending |
| 10 | Frontend | Pending |
| 11 | Hybrid retrieval | Pending |
| 12 | Summarization and comparison | Pending |
| 13 | RAG evaluation | Pending |
| 14 | Testing | Pending |
| 15 | Security and performance | Pending |
| 16 | Deployment | Pending |
| 17 | GitHub documentation | Pending |
| 18 | Portfolio preparation | Pending |

## Scope plan (2–3 weeks)

- **MVP (week 1–1.5):** phases 0–10. The goal is an end-to-end loop: upload, ingest, ask, get a cited answer.
- **Advanced (week 2–2.5):** phases 11–13. Hybrid retrieval comes first, then evaluation, then summarization and comparison.
- **Hardening and launch (final days):** phases 14–18. Tests are also written inside every earlier phase; phase 14 fills the gaps.

If time runs short, defer in this order: document comparison, then summarization, then reranking. Testing, security and citation correctness are never deferred.

## Phase log

### Phase 0: Initial folder structure
- Git repository initialized locally (branch `main`).
- Next.js app scaffolded with create-next-app (TypeScript, Tailwind, ESLint, App Router, `src/`).
- Backend package layout, RAG module stubs, dependency lists, tool config.
- Docker Compose for PostgreSQL + pgvector and Redis.
- Environment templates, `.gitignore`, `.gitattributes`, README, LICENSE, docs.
- Verified: frontend lint + production build pass; backend dependencies install cleanly
  on Python 3.12.10 (`pip check` OK); app and all RAG modules import; `ruff check` passes;
  secrets, `.venv`, `node_modules` and uploads are git-ignored.

### Phase 1: Environment setup
- Local `.env` files generated with random secrets (git-ignored); Postgres 17.12 + pgvector 1.0.0
  and Redis running in Docker and reporting healthy.
- Backend: validated settings, logging, lazy SQLAlchemy engine/session, CORS, liveness and
  readiness endpoints (database + pgvector, Redis, LLM provider + configured models).
- Frontend: typed API client, health service, System status panel on the home page.
- Exact dependency versions pinned; README run instructions for all three terminals.
- Verified: 22 backend tests pass (90% coverage); ruff clean; frontend lint, typecheck and build
  pass; live readiness returns 200 against real services; stopping Redis and Postgres returns
  503 with sanitized details and recovers on restart; CORS allows only `localhost:3000`; the
  database password never appears in API logs.
- Performance fixes found by measuring: `localhost` → `127.0.0.1` (Windows IPv6 fallback added
  ~2 s per call) and a shared HTTP client (a new client costs ~0.5 s). Warm readiness: ~2.8 s → ~50 ms.

### Phase 2: Database design
- SQLAlchemy models for users, workspaces, workspace members, documents, document chunks,
  conversations, messages and citations; constraint naming convention; UUID keys.
- Alembic set up (`backend/alembic.ini`, `backend/migrations/`); migration `0001` creates the
  schema and enables pgvector, with the vector dimension taken from `EMBEDDING_DIMENSIONS`.
- Database-enforced rules: chunk/document workspace consistency (composite foreign key,
  ADR-008), one owner per workspace, lowercase unique emails, status/role CHECKs, no duplicate
  uploads per workspace, `error_message` iff `failed`. HNSW (cosine) and GIN (full-text) indexes.
- Readiness now also fails on a pending migration or an embedding-dimension mismatch.
  `EMBEDDING_DIMENSIONS` is capped at 2,000 (the HNSW limit).
- Verified: 56 backend tests pass (95% coverage), including 32 integration tests against a real
  `contextiq_test` database that is recreated, migrated up, down and up again on every run;
  `alembic check` reports no drift; ruff clean; live readiness returns 200 on the migrated dev
  database; `EXPLAIN` confirms the HNSW index serves workspace-filtered vector search.
- Found by testing: the planner applies the workspace filter while scanning the HNSW index, so
  large multi-workspace corpora can return fewer than K rows. Iterative index scans are planned
  for Phase 7.

### Phase 3: Authentication
- `POST /auth/register`, `POST /auth/login` (both return a JWT and the user), `GET /users/me`.
- Argon2 password hashing with automatic upgrade of outdated hashes at login; HS256 JWTs with
  the algorithm pinned and `sub`/`iat`/`exp`/`type` required; `jti` for future revocation.
- `CurrentUser` dependency for every later protected endpoint: 401 + `WWW-Authenticate: Bearer`,
  and deleted or disabled accounts are rejected even with an unexpired token.
- No account discovery through login: one error message and equal timing (dummy hash check).
  Emails are case-insensitive. Concurrent duplicate registrations are caught by the unique
  constraint, not a check-then-insert.
- Verified: 91 backend tests pass (97% coverage), including expired, tampered, `alg: none`,
  wrong-algorithm, wrong-type and missing-expiry tokens, and hash upgrade at login. Ruff clean.
  Live run against the dev database: register 201, login 200, `/users/me` 200, wrong password
  401, no token 401; the password never appears in the server log; the OpenAPI schema exposes
  the Bearer scheme for the **Authorize** button.
- Deferred: rate limiting (Phase 15); login and register pages (Phase 10).
