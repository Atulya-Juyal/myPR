"""Shared test fixtures."""

from __future__ import annotations

import pytest
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        app_env="test",
        app_version="0.1.0-test",
        log_level="WARNING",
        log_format="json",
        gemini_api_key=None,
        github_token=None,
        langsmith_tracing=False,
        langsmith_api_key=None,
        allowed_origins=["http://localhost:3000"],
    )


@pytest.fixture()
def client(test_settings: Settings) -> TestClient:
    app = create_app(test_settings)
    with TestClient(app) as test_client:
        yield test_client
