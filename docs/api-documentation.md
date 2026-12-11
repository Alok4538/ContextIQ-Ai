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

## Authentication

Tokens are JWTs (HS256) that expire after `ACCESS_TOKEN_EXPIRE_MINUTES` (default 60). Send one as `Authorization: Bearer <access_token>`. In the interactive docs at `/docs`, click **Authorize** and paste the token. There are no refresh tokens: when a token expires, the user logs in again. Logout means the client discards its token (ADR-004).

### `POST /api/v1/auth/register`

Creates an account and signs it in.

**Request**
```json
{ "email": "ada@example.com", "password": "correct horse battery staple", "full_name": "Ada Lovelace" }
```

| Field | Rules |
|---|---|
| `email` | A valid email address. Stored lowercase; emails are case-insensitive everywhere. |
| `password` | 8–128 characters, not only whitespace. No composition rules (NIST SP 800-63B: length matters, forced symbols don't). |
| `full_name` | Optional, up to 100 characters. Trimmed; blank becomes `null`. |

**201 Created**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "d2f10de3-a33b-4f1b-825e-a3685945d26d",
    "email": "ada@example.com",
    "full_name": "Ada Lovelace",
    "created_at": "2026-12-11T11:14:42.389501Z"
  }
}
```

| Status | When |
|---|---|
| 409 | `{"detail": "An account with this email already exists"}` (in any letter case) |
| 422 | Validation failed; `detail` lists each invalid field |

### `POST /api/v1/auth/login`

**Request:** `{ "email": "...", "password": "..." }`. **200 OK:** same body as register.

| Status | When |
|---|---|
| 401 | `{"detail": "Incorrect email or password"}`. The same message and the same timing whether the email is unknown or the password is wrong, so login can't be used to discover accounts. |
| 403 | `{"detail": "Account is disabled"}`. Only returned after a correct password. |

### `GET /api/v1/users/me`

Returns the signed-in user (the `user` object above). Requires a token.

### Errors on every protected endpoint

**401** with `WWW-Authenticate: Bearer` and one of two messages:
- `{"detail": "Not authenticated"}`: no `Authorization: Bearer` header.
- `{"detail": "Invalid or expired token"}`: bad signature, expired, malformed, wrong algorithm, or the account was deleted or disabled. The specific reason is deliberately not disclosed.
