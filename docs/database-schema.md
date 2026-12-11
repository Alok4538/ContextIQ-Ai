# Database Schema

PostgreSQL 17 with pgvector. The schema is defined by the SQLAlchemy models in `backend/app/<domain>/models.py` and created by Alembic migrations in `backend/migrations/versions/`. `tests/test_database.py` checks that the two never drift apart.

## Entity-relationship diagram

```mermaid
erDiagram
    users ||--o{ workspace_members : "belongs to"
    workspaces ||--o{ workspace_members : "has"
    workspaces ||--o{ documents : "contains"
    users |o--o{ documents : "uploaded"
    documents ||--o{ document_chunks : "split into"
    workspaces ||--o{ conversations : "contains"
    users ||--o{ conversations : "started"
    conversations ||--o{ messages : "has"
    messages ||--o{ citations : "cites"
    document_chunks |o--o{ citations : "cited by"
    documents |o--o{ citations : "cited by"

    users {
        uuid id PK
        varchar email UK "stored lowercase"
        varchar password_hash
        varchar full_name
        bool is_active
    }
    workspaces {
        uuid id PK
        varchar name
        text description
    }
    workspace_members {
        uuid workspace_id PK,FK
        uuid user_id PK,FK
        varchar role "owner | member"
    }
    documents {
        uuid id PK
        uuid workspace_id FK
        uuid uploaded_by_id FK "nullable"
        varchar filename
        varchar content_type
        bigint size_bytes
        char content_hash "SHA-256"
        varchar storage_path UK
        varchar status "uploaded | processing | completed | failed"
        text error_message
        int page_count
        int chunk_count
        timestamptz processed_at
    }
    document_chunks {
        uuid id PK
        uuid document_id FK
        uuid workspace_id FK "must equal the document's"
        int chunk_index
        text content
        int token_count
        int page_number
        jsonb metadata
        vector embedding "vector(EMBEDDING_DIMENSIONS)"
        tsvector search_vector "generated from content"
    }
    conversations {
        uuid id PK
        uuid workspace_id FK
        uuid user_id FK
        varchar title
    }
    messages {
        uuid id PK
        uuid conversation_id FK
        varchar role "user | assistant"
        text content
        varchar model
        int latency_ms
    }
    citations {
        uuid id PK
        uuid message_id FK
        uuid chunk_id FK "nullable"
        uuid document_id FK "nullable"
        int citation_number
        varchar document_filename "snapshot"
        int page_number "snapshot"
        text quote "snapshot"
        float relevance_score
    }
```

All tables have `created_at` (`timestamptz`, default `now()`), and tables whose rows are edited also have `updated_at`. `workspace_members` uses `joined_at`.

## Tables

| Table | Purpose | Notable rules |
|---|---|---|
| `users` | Accounts | `email` unique; a CHECK requires lowercase, so uniqueness is case-insensitive and lookups use the index |
| `workspaces` | A collection of documents and conversations | Name can't be blank |
| `workspace_members` | Who can access a workspace, and with which role | Primary key `(workspace_id, user_id)`; a partial unique index allows **at most one owner** per workspace |
| `documents` | Uploaded file metadata and processing status | Same file (by SHA-256) can't be uploaded twice to one workspace; `error_message` is set **if and only if** `status = 'failed'`; `storage_path` is server-generated, never the user's filename |
| `document_chunks` | Retrieval units: text, position, embedding, full-text vector | `(document_id, chunk_index)` unique; `workspace_id` must match the document's (composite foreign key) |
| `conversations` | A chat thread in a workspace, private to the user who started it | |
| `messages` | Questions and answers | `created_at` uses `clock_timestamp()`, so a question and answer saved in one transaction still sort correctly |
| `citations` | Links an answer's `[n]` markers to chunks | `(message_id, citation_number)` unique; keeps a snapshot of the cited text |

## Design decisions

- **UUID primary keys.** IDs appear in URLs; UUIDs don't reveal how many rows exist and can't be enumerated. They're generated in Python (so an object has its ID before flush), with `gen_random_uuid()` as a server default for rows inserted in SQL.
- **CHECK constraints instead of PostgreSQL ENUM types** for `status` and `role`. Adding a value is a one-line migration; an ENUM needs `ALTER TYPE` and can never drop a value. Python code uses `StrEnum`s (`DocumentStatus`, `WorkspaceRole`, `MessageRole`) with the same values.
- **Ownership is a membership role,** not an `owner_id` column, so "who can access this workspace" has one source of truth.
- **`document_chunks.workspace_id` is copied from the document** so retrieval can filter by workspace in the same query as the vector search, without a join (ADR-001). A composite foreign key `(document_id, workspace_id) → documents(id, workspace_id)` makes it impossible for a chunk to be filed under the wrong workspace. That's the last line of defence against cross-workspace leakage, so it's enforced by the database, not just by application code. See ADR-008.
- **Citations are snapshots.** When a document is deleted, its chunks cascade away and the citation's `chunk_id`/`document_id` become `NULL`, but the file name, page and quoted text remain, so old answers stay readable.
- **Named constraints.** A naming convention (`pk_`, `fk_`, `uq_`, `ck_`, `ix_`) gives every constraint a deterministic name. Later migrations can drop them by name, and services can map a violation (for example `uq_documents_workspace_id_content_hash`) to a specific API error such as 409 Conflict.

## Deletion behaviour

| When this is deleted | These are deleted (CASCADE) | These are kept, reference set to NULL |
|---|---|---|
| User | Memberships, the user's conversations (and their messages) | Documents they uploaded (`uploaded_by_id`) |
| Workspace | Memberships, documents, chunks, conversations, messages, citations | |
| Document | Its chunks | Citations (`document_id`, `chunk_id`) |
| Conversation | Messages, citations | |

Uploaded files on disk are removed by the service layer (Phase 5), not by the database.

## Indexes

| Index | Serves |
|---|---|
| `ix_document_chunks_embedding_hnsw` (HNSW, `vector_cosine_ops`) | Semantic search ordered by cosine distance (`<=>`) |
| `ix_document_chunks_search_vector` (GIN) | Full-text search for hybrid retrieval (Phase 11) |
| `ix_document_chunks_workspace_id` | Workspace-filtered queries on chunks |
| `ix_documents_workspace_id_created_at` | A workspace's document list, newest first |
| `ix_conversations_workspace_id_user_id_updated_at` | "My recent conversations in this workspace" |
| `ix_messages_conversation_id_created_at` | A conversation's messages in order |
| `ix_workspace_members_user_id` | "Workspaces I belong to" |
| Indexes on `conversations.user_id`, `documents.uploaded_by_id`, `citations.chunk_id`, `citations.document_id` | Foreign-key lookups on delete (PostgreSQL doesn't index referencing columns automatically) |

**Note for Phase 7:** with a workspace filter, the HNSW index scan applies the filter to the candidates it finds (verified with `EXPLAIN`). In a large, multi-workspace corpus, that can return fewer than K rows. Retrieval should enable pgvector's iterative index scans (`SET LOCAL hnsw.iterative_scan = relaxed_order`) and be tested for this.

## Embedding dimension

The `embedding` column is `vector(N)`, where `N` is `EMBEDDING_DIMENSIONS` at the time migration `0001` runs (local default `nomic-embed-text` = 768). PostgreSQL rejects vectors of any other length. Readiness (`GET /health/ready`) fails with a clear message if the column's dimension differs from the current setting. That happens when the embedding model is changed without a migration and re-embedding. HNSW indexes support up to 2,000 dimensions for `vector`.

## Migrations

Run from the backend terminal with the venv active:

```powershell
alembic upgrade head                              # apply all migrations
alembic current                                   # show the database's revision
alembic downgrade -1                              # undo the last migration
alembic revision --autogenerate -m "add x to y"   # draft a migration from model changes
alembic check                                     # fail if models and migrations differ
```

Autogenerated migrations are always reviewed by hand. Autogenerate can't detect everything (for example, renamed columns appear as a drop plus an add).
