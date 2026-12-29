"""Unit tests for health and readiness endpoints."""

from __future__ import annotations

from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from pydantic import SecretStr


def test_health_returns_ok_and_security_headers(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "pr-lens-backend",
        "version": "0.1.0-test",
        "environment": "test",
    }
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-request-id"]


def test_health_preserves_valid_request_id(client: TestClient) -> None:
    response = client.get("/api/health", headers={"X-Request-ID": "req-abc-123"})
    assert response.status_code == 200
    assert response.headers["x-request-id"] == "req-abc-123"


def test_readiness_degraded_without_gemini_key(client: TestClient) -> None:
    response = client.get("/api/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "degraded"
    assert data["checks"] == {
        "gemini_configured": False,
        "github_token_configured": False,
        "langsmith_configured": False,
        "cache_enabled": True,
    }


def test_readiness_ready_with_keys_never_leaks_secrets() -> None:
    secret_gemini = "AIzaSySecretValueForTesting1234567890"
    secret_github = "ghp_1234567890abcdefghijklmnopqrstuvwxyz"
    secret_langsmith = "lsv2_pt_1234567890abcdefghijklmnop"

    settings = Settings(
        app_env="test",
        gemini_api_key=SecretStr(secret_gemini),
        github_token=SecretStr(secret_github),
        langsmith_tracing=True,
        langsmith_api_key=SecretStr(secret_langsmith),
    )
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get("/api/health/ready")

    assert response.status_code == 200
    body = response.text
    assert secret_gemini not in body
    assert secret_github not in body
    assert secret_langsmith not in body
    assert response.json()["status"] == "ready"
    assert response.json()["checks"] == {
        "gemini_configured": True,
        "github_token_configured": True,
        "langsmith_configured": True,
        "cache_enabled": True,
    }
