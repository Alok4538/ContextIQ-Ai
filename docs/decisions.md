# Architecture Decision Records

Short records of significant decisions: context, decision, consequences.

## ADR-001: pgvector instead of a dedicated vector database
- **Context:** We need relational data (users, workspaces, permissions) and vector search.
- **Decision:** Store embeddings in PostgreSQL with pgvector.
- **Consequences:** One database to run and back up. Authorization filters and vector search run in the same SQL query, which is the strongest guard against cross-workspace leakage. Full-text search for hybrid retrieval is built in. This is fine for the scale of this project; a dedicated vector DB only pays off at much larger corpus sizes.

## ADR-002: Celery + Redis for document ingestion
- **Context:** Extraction and embedding a large PDF can take tens of seconds and call an external API with rate limits.
- **Decision:** Run ingestion in a Celery worker with Redis as the broker. FastAPI's `BackgroundTasks` was considered but rejected: it runs in the API process, has no retries, and loses work on restart.
- **Consequences:** One extra process to run locally and in deployment. Upload requests return immediately, and status is tracked in the `documents` table.

## ADR-003: Pluggable LLM provider; Ollama for local development
- **Context:** Development should cost nothing and not depend on an API key, but the deployed demo can't reach a model running on a developer laptop, and free hosting (Render) can't run Ollama.
- **Decision:** All LLM calls go through the `openai` Python SDK pointed at a configurable `LLM_BASE_URL`. Local development uses Ollama's OpenAI-compatible endpoint with `nomic-embed-text` (768-dim embeddings) and `llama3.2:3b` (chat). The production provider is chosen at deployment (Phase 16) and is a configuration change only.
- **Verified:** Both models work through the `openai` SDK against Ollama 0.40.21 (768-dim vectors; ~1.7 s warm for a short chat completion on a Ryzen 7 5825U CPU).
- **Consequences:**
  - The vector dimension is a setting (`EMBEDDING_DIMENSIONS`) read by the migration, not a hardcoded constant. Each database must use a single embedding model, and switching models means re-embedding every chunk.
  - Small local models follow citation instructions inconsistently. In testing, the same prompt at temperature 0 cited `[chunk 1]` on one run and omitted the citation on the next. Citation correctness is therefore enforced in code: cited chunk IDs are validated against the retrieved set, and the prompt alone is not trusted.
  - CPU-only inference is slow for long prompts; context size and top-K must be tuned with real measurements in Phase 8.

## ADR-004: Stateless JWT access tokens
- **Context:** The frontend (Vercel) and API (Render) are on different domains.
- **Decision:** Short-lived JWT access tokens signed with HS256, passwords hashed with Argon2.
- **Consequences:** Simple to scale. Logout is client-side token disposal; server-side revocation is a documented future improvement.

## ADR-005: Workspace-scoped frontend routes
- **Context:** The brief listed `documents/` and `chat/` as top-level pages, but both always belong to a workspace.
- **Decision:** Use `/workspaces/[workspaceId]/documents` and `/workspaces/[workspaceId]/chat`, with Next.js route groups `(auth)` and `(app)` to give public and signed-in pages separate layouts. Route groups don't appear in URLs.
- **Consequences:** URLs mirror the authorization boundary, and the signed-in layout (sidebar, auth guard) is written once.
