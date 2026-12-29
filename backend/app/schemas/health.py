"""Health and readiness endpoint schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    """Lightweight liveness check response."""

    model_config = ConfigDict(frozen=True)

    status: Literal["ok"] = "ok"
    service: str = "pr-lens-backend"
    version: str
    environment: str


class ReadinessChecks(BaseModel):
    """Non-secret configuration flags exposed by the readiness probe."""

    model_config = ConfigDict(frozen=True)

    gemini_configured: bool
    github_token_configured: bool
    langsmith_configured: bool
    cache_enabled: bool


class ReadinessResponse(BaseModel):
    """Readiness response indicating whether runtime dependencies are configured."""

    model_config = ConfigDict(frozen=True)

    status: Literal["ready", "degraded"]
    service: str = "pr-lens-backend"
    version: str
    environment: str
    prompt_version: str
    checks: ReadinessChecks
