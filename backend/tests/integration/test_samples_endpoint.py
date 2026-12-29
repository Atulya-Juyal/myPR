"""Integration tests for GET /api/samples endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_get_samples_lists_four_public_summaries_without_eval_hints(client: TestClient) -> None:
    response = client.get("/api/samples")
    assert response.status_code == 200
    body = response.json()
    assert "eval_hints" not in response.text
    assert len(body["samples"]) == 4
    first = body["samples"][0]
    assert first["id"] == "auth-sql-injection"
    assert first["languages"] == ["python"]
    assert first["changed_files"] == 3


def test_get_single_sample_and_missing_sample_404(client: TestClient) -> None:
    found = client.get("/api/samples/ssrf-path-traversal")
    assert found.status_code == 200
    assert found.json()["id"] == "ssrf-path-traversal"

    missing = client.get("/api/samples/unknown-sample")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "PR_NOT_FOUND"
