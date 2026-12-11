# API Documentation

> Endpoints are documented here once implemented and tested. FastAPI also serves interactive docs at `/docs` (Swagger UI) and `/redoc` while the backend runs.

## Conventions

- Base path: `/api/v1`
- Auth: `Authorization: Bearer <JWT>` on all endpoints except register, login and health.
- Errors: JSON body `{"detail": "..."}` with an appropriate HTTP status.
- Missing resource and resource in a workspace you don't belong to both return **404**, so IDs can't be probed.
- CORS: only origins listed in `CORS_ORIGINS` may call the API from a browser.

## Health

### `GET /api/v1/health`: liveness

Confirms the API process is running. It never touches dependencies, so a hosting platform's health probe won't restart the API just because the LLM provider or Redis is down.

**200 OK**
```json
{ "status": "ok", "service": "contextiq-api", "version": "0.1.0", "environment": "development" }
```

### `GET /api/v1/health/ready`: readiness

Checks every dependency the API needs, in parallel, with a 3 s timeout each:

| Check | Passes when |
|---|---|
| `database` | PostgreSQL answers `SELECT 1`, the `vector` (pgvector) extension is installed, the schema is at the newest migration, **and** the embedding column's dimension equals `EMBEDDING_DIMENSIONS` |
| `redis` | Redis answers `PING` |
| `llm` | The LLM provider's `GET /models` succeeds **and** lists both `CHAT_MODEL` and `EMBEDDING_MODEL` |

**200 OK**: all checks pass
```json
{
  "status": "ok",
  "checks": {
    "database": { "status": "ok", "latency_ms": 9.1, "detail": null },
    "redis":    { "status": "ok", "latency_ms": 11.2, "detail": null },
    "llm":      { "status": "ok", "latency_ms": 41.2, "detail": null }
  }
}
```

**503 Service Unavailable**: at least one check failed. The body has the same shape, with `"status": "degraded"` and a `detail` for each failed check:
```json
{ "status": "error", "latency_ms": 2073.6, "detail": "unreachable (ConnectionError)" }
```

`detail` is safe to show to users. Known problems get a specific message (for example `pgvector extension is not installed in the database`). Unexpected errors are reported only by exception type, so connection strings, hostnames and credentials never appear in responses. The full error is written to the server log.
