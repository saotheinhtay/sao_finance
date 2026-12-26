from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"\n    assert response.json()["service"] == "api"


def test_readiness_checks_database_and_redis() -> None:
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok", "redis": "ok"}



def test_liveness_alias_and_request_correlation_id() -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.headers.get("x-request-id")


def test_request_id_rejects_untrusted_non_uuid_header() -> None:
    response = client.get("/health", headers={"X-Request-ID": "not-a-valid-id"})
    assert response.status_code == 200
    returned = response.headers["x-request-id"]
    assert returned != "not-a-valid-id"
    import uuid
    assert str(uuid.UUID(returned)) == returned


def test_metrics_endpoint_is_disabled_by_default(monkeypatch) -> None:
    from app.core.config import settings
    monkeypatch.setattr(settings, "metrics_enabled", False)
    response = client.get("/metrics")
    assert response.status_code == 404


def test_metrics_endpoint_requires_bearer_token(monkeypatch) -> None:
    from app.core.config import settings
    monkeypatch.setattr(settings, "metrics_enabled", True)
    monkeypatch.setattr(settings, "metrics_token", "test-metrics-secret")
    assert client.get("/metrics").status_code == 404
    response = client.get("/metrics", headers={"Authorization": "Bearer test-metrics-secret"})
    assert response.status_code == 200
    assert "sao_http_requests_total" in response.text
