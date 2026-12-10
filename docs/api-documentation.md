# API Documentation

> Endpoints are documented here once implemented and tested. FastAPI also serves interactive docs at `/docs` (Swagger UI) and `/redoc` while the backend runs.

## Conventions

- Base path: `/api/v1`
- Auth: `Authorization: Bearer <JWT>` on all endpoints except register, login and health.
- Errors: JSON body `{"detail": "..."}` with an appropriate HTTP status.
- Missing resource and resource in a workspace you don't belong to both return **404**, so IDs can't be probed.

## Endpoints

_None implemented yet. The health check arrives in Phase 1._
