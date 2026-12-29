"""Health and readiness endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.schemas.health import HealthResponse, ReadinessChecks, ReadinessResponse

router = APIRouter(prefix="/api", tags=["health"])
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/health", response_model=HealthResponse)
async def health(settings: SettingsDep) -> HealthResponse:
    """Liveness probe used by Render health checks and frontend warm-up pings."""
    return HealthResponse(
        version=settings.app_version,
        environment=settings.app_env,
    )


@router.get("/health/ready", response_model=ReadinessResponse)
async def readiness(settings: SettingsDep) -> ReadinessResponse:
    """Readiness probe reporting non-secret configuration status."""
    checks = ReadinessChecks(
        gemini_configured=settings.is_gemini_configured,
        github_token_configured=settings.is_github_token_configured,
        langsmith_configured=settings.is_langsmith_configured,
        cache_enabled=settings.enable_cache,
    )
    status = "ready" if checks.gemini_configured else "degraded"
    return ReadinessResponse(
        status=status,
        version=settings.app_version,
        environment=settings.app_env,
        prompt_version=settings.prompt_version,
        checks=checks,
    )
