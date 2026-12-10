from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient

from app import __version__
from app.core.config import get_settings
from app.health import service
from app.health.service import HealthCheck, HealthCheckError

MakeClient = Callable[[dict[str, HealthCheck] | None], TestClient]


def ok() -> None:
    return None


def test_liveness_returns_service_info(make_client: MakeClient) -> None:
    response = make_client(None).get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "contextiq-api",
        "version": __version__,
        "environment": "test",
    }


def test_readiness_ok_when_all_checks_pass(make_client: MakeClient) -> None:
    client = make_client({"database": ok, "redis": ok, "llm": ok})

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert set(body["checks"]) == {"database", "redis", "llm"}
    assert all(check["status"] == "ok" for check in body["checks"].values())


def test_readiness_returns_503_with_safe_detail_on_known_failure(make_client: MakeClient) -> None:
    def no_pgvector() -> None:
        raise HealthCheckError("pgvector extension is not installed in the database")

    client = make_client({"database": no_pgvector, "redis": ok})

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["database"] == {
        "status": "error",
        "latency_ms": body["checks"]["database"]["latency_ms"],
        "detail": "pgvector extension is not installed in the database",
    }
    assert body["checks"]["redis"]["status"] == "ok"


def test_readiness_hides_unexpected_error_messages(make_client: MakeClient) -> None:
    def leaky() -> None:
        raise ConnectionError("could not connect: password=hunter2 host=10.0.0.5")

    response = make_client({"database": leaky}).get("/api/v1/health/ready")

    assert response.status_code == 503
    detail = response.json()["checks"]["database"]["detail"]
    assert detail == "unreachable (ConnectionError)"
    assert "hunter2" not in response.text
    assert "10.0.0.5" not in response.text


def test_cors_allows_configured_origin(make_client: MakeClient) -> None:
    response = make_client(None).options(
        "/api/v1/health",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_cors_rejects_unknown_origin(make_client: MakeClient) -> None:
    response = make_client(None).options(
        "/api/v1/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )

    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(
    ("model", "available", "expected"),
    [
        ("llama3.2:3b", {"llama3.2:3b"}, True),
        ("nomic-embed-text", {"nomic-embed-text:latest"}, True),
        ("nomic-embed-text", {"nomic-embed-text:v1.5"}, False),
        ("gpt-x", set(), False),
    ],
)
def test_model_available(model: str, available: set[str], expected: bool) -> None:
    assert service.model_available(model, available) is expected


def fake_llm_client(model_ids: list[str], status_code: int = 200) -> httpx.Client:
    """An httpx client whose transport answers GET /models without any network."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.url == "http://llm.test/v1/models"
        return httpx.Response(status_code, json={"data": [{"id": i} for i in model_ids]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    client.seen = seen  # type: ignore[attr-defined]
    return client


def test_check_llm_passes_when_models_present() -> None:
    service.check_llm(get_settings(), fake_llm_client(["test-chat", "test-embed:latest"]))


def test_check_llm_reports_missing_models() -> None:
    with pytest.raises(HealthCheckError, match="test-chat, test-embed"):
        service.check_llm(get_settings(), fake_llm_client(["other"]))


def test_check_llm_raises_on_http_error() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        service.check_llm(get_settings(), fake_llm_client([], status_code=401))


def test_check_llm_sends_api_key_only_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    client = fake_llm_client(["test-chat", "test-embed"])
    service.check_llm(get_settings(), client)
    assert "authorization" not in client.seen[-1].headers  # type: ignore[attr-defined]

    monkeypatch.setenv("LLM_API_KEY", "sk-test")
    get_settings.cache_clear()
    service.check_llm(get_settings(), client)
    assert client.seen[-1].headers["authorization"] == "Bearer sk-test"  # type: ignore[attr-defined]
