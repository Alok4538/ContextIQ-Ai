# Database Schema

> Draft. Columns, indexes, constraints and the ER diagram are finalized and migrated in Phase 2.

| Table | Purpose |
|---|---|
| `users` | Accounts: email (unique), password hash, timestamps |
| `workspaces` | A collection of documents and conversations, with an owner |
| `workspace_members` | User ↔ workspace membership with a role (owner, member) |
| `documents` | Uploaded file metadata, content hash, processing status |
| `document_chunks` | Chunk text, index, page number, metadata, embedding `vector(N)`, full-text `tsvector` |
| `conversations` | A chat thread inside a workspace |
| `messages` | User and assistant messages in a conversation |
| `citations` | Links an assistant message to the exact chunks it cited |

The embedding dimension `N` comes from the `EMBEDDING_DIMENSIONS` setting and must match the embedding model (local default `nomic-embed-text` = 768). Changing the model requires a migration and re-embedding.
