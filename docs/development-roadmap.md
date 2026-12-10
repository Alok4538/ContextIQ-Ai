# Development Roadmap

Statuses: Pending · In Progress · Blocked · Testing · Completed

| Phase | Description | Status |
|---|---|---|
| 0 | Initial folder structure | Completed |
| 1 | Environment setup | Pending |
| 2 | Database design | Pending |
| 3 | Authentication | Pending |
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
