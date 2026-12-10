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

Full instructions arrive with Phase 1. In outline:

```bash
# project root: start Postgres + Redis
cp .env.example .env          # set POSTGRES_PASSWORD
docker compose up -d

# backend terminal
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
cp .env.example .env          # fill in values
uvicorn app.main:app --reload

# frontend terminal
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

## License

[MIT](LICENSE)
