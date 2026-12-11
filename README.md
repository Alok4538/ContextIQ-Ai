# ContextIQ AI: Multi-Document RAG Knowledge Assistant

> **Status: in development.** See [docs/development-roadmap.md](docs/development-roadmap.md) for progress. This README describes the project as it stands; features are listed only once they work.

ContextIQ AI lets users upload PDF, DOCX and TXT documents into workspaces, ask questions across them, and get answers grounded in the documents, with citations to the exact source document and page.

## Planned features

- Workspaces with membership-based access control
- Document upload with background ingestion (extract, clean, chunk, embed)
- Semantic search with pgvector, then hybrid search (vector + PostgreSQL full-text)
- Retrieval-augmented answers with verifiable citations
- Conversation history
- Document summarization and comparison
- A RAG evaluation dashboard (Precision@K, Recall@K, MRR, faithfulness)

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| Data | PostgreSQL 17 + pgvector, PostgreSQL full-text search |
| Background jobs | Celery + Redis |
| AI | Any OpenAI-compatible API; Ollama locally (`nomic-embed-text`, `llama3.2:3b`), hosted provider in production |
| Infra | Docker Compose (local), Vercel (frontend), Render (backend) |

## Repository layout

```
frontend/   Next.js app (pages under src/app, UI in src/components, API calls in src/services)
backend/    FastAPI app (app/<domain> modules, app/rag pipeline, Alembic migrations, tests)
docs/       Architecture, schema, API, roadmap and decision records
scripts/    Developer helper scripts
```

## Local setup

Prerequisites: Node.js 20+, Python 3.12, Docker Desktop, Git, and [Ollama](https://ollama.com) with the models pulled:

```bash
ollama pull nomic-embed-text
ollama pull llama3.2:3b
```

You need three terminals. Commands are shown for Windows PowerShell; on macOS or Linux use `cp` instead of `copy` and `source .venv/bin/activate` to activate the virtual environment.

### 1. Infrastructure (project root terminal)

```powershell
copy .env.example .env         # then set POSTGRES_PASSWORD to a long random value
docker compose up -d
docker compose ps              # db and redis should both show "healthy"
```

### 2. Backend (backend terminal)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1     # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements-dev.txt
copy .env.example .env         # set the database passwords and JWT_SECRET_KEY (see comments in the file)
alembic upgrade head           # create or update the database schema (also enables pgvector)
uvicorn app.main:app --reload  # http://127.0.0.1:8000
```

### 3. Frontend (frontend terminal)

```powershell
cd frontend
copy .env.example .env.local
npm install
npm run dev                    # http://localhost:3000
```

### Check that everything is connected

| URL | Expect |
|---|---|
| http://localhost:3000 | The home page's **System status** panel shows every component as OK |
| http://127.0.0.1:8000/api/v1/health/ready | `"status": "ok"` for database, redis and llm (HTTP 503 with details if one is down) |
| http://127.0.0.1:8000/docs | Interactive API documentation |

### Tests and quality checks

```powershell
# backend terminal (venv active)
pytest                         # add --cov=app for a coverage report
                               # database tests use TEST_DATABASE_URL (recreated on each run)
alembic check                  # models and migrations agree
ruff check .
ruff format --check .

# frontend terminal
npm run lint
npm run typecheck
npm run build
```

### Troubleshooting

- **Requests to Ollama, Postgres or Redis take ~2 s longer than they should (Windows):** use `127.0.0.1`, not `localhost`, in `backend/.env`. On Windows, `localhost` resolves to IPv6 first, and Ollama only listens on IPv4. The templates already use `127.0.0.1`.
- **`docker` is not recognized:** close and reopen the terminal (or VS Code) after installing Docker Desktop.
- **Readiness says the schema is at revision `none` or an older one:** run `alembic upgrade head` in the backend terminal.
- **Readiness says the embedding column has the wrong number of dimensions:** `EMBEDDING_DIMENSIONS` no longer matches the database, usually because the embedding model changed. See [docs/database-schema.md](docs/database-schema.md#embedding-dimension).
- **Database tests are skipped:** set `TEST_DATABASE_URL` in `backend/.env` (see `.env.example`) and make sure Docker is running.
- **Readiness says a model is not available:** run `ollama pull <model>` for the model named in `backend/.env`.

## License

[MIT](LICENSE)
