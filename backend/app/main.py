"""FastAPI application factory, lifespan, middleware, and exception handlers."""

from __future__ import annotations

import asyncio
import os
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress

import httpx
import structlog
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes_health import router as health_router
from app.api.routes_reviews import router as reviews_router
from app.api.routes_samples import router as samples_router
from app.config import Settings, get_settings
from app.observability.errors import ErrorCode, ErrorDetail, PRLensError
from app.observability.logging import configure_logging, get_logger
from app.observability.tracing import configure_langsmith_env
from app.services.cache import ReviewCache
from app.services.github_client import GitHubClient
from app.services.llm import ReviewerLLM, build_reviewer_llm
from app.services.rate_limiter import SlidingWindowRateLimiter

_REQUEST_ID_HEADER = "X-Request-ID"
logger = get_logger(__name__)


def _resolve_keep_alive_url(settings: Settings) -> str | None:
    if settings.keep_alive_url and settings.keep_alive_url.strip():
        return settings.keep_alive_url.strip()
    render_url = os.environ.get("RENDER_EXTERNAL_URL", "").strip()
    if render_url:
        return f"{render_url.rstrip('/')}/api/health"
    return None


async def _keep_alive_loop(url: str, interval_seconds: float) -> None:
    async with httpx.AsyncClient(timeout=15.0) as client:
        while True:
            await asyncio.sleep(interval_seconds)
            try:
                response = await client.get(url)
                logger.info("keep_alive.ping", url=url, status_code=response.status_code)
            except Exception as exc:
                logger.warning("keep_alive.ping_failed", url=url, error=str(exc))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    configure_logging(
        log_level=settings.log_level,
        log_format=settings.log_format,
        secrets_to_redact=settings.secret_values(),
    )
    configure_langsmith_env(settings)
    logger.info(
        "app.started",
        app_env=settings.app_env,
        version=settings.app_version,
        gemini_configured=settings.is_gemini_configured,
        github_token_configured=settings.is_github_token_configured,
        langsmith_configured=settings.is_langsmith_configured,
    )

    keep_alive_task: asyncio.Task[None] | None = None
    if settings.keep_alive_enabled:
        target_url = _resolve_keep_alive_url(settings)
        if target_url:
            logger.info(
                "keep_alive.started",
                url=target_url,
                interval_seconds=settings.keep_alive_interval_seconds,
            )
            keep_alive_task = asyncio.create_task(
                _keep_alive_loop(target_url, settings.keep_alive_interval_seconds)
            )
        else:
            logger.warning("keep_alive.skipped_no_url")

    try:
        yield
    finally:
        if keep_alive_task is not None:
            keep_alive_task.cancel()
            with suppress(asyncio.CancelledError):
                await keep_alive_task
        logger.info("app.stopped")


def _default_github_client_factory(settings: Settings) -> GitHubClient:
    token = settings.github_token.get_secret_value() if settings.github_token else None
    return GitHubClient(token=token, base_url=settings.github_api_base_url)


def create_app(
    settings: Settings | None = None,
    *,
    github_client_factory: Callable[[Settings], GitHubClient] | None = None,
    llm_factory: Callable[[Settings], ReviewerLLM] | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()

    app = FastAPI(
        title="PR-Lens API",
        version=resolved_settings.app_version,
        description="Autonomous PR & Code Review Sandbox API with SSE streaming.",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.rate_limiter = SlidingWindowRateLimiter(
        max_requests=resolved_settings.rate_limit_rpm,
        window_seconds=60.0,
    )
    app.state.review_cache = ReviewCache(
        enabled=resolved_settings.enable_cache,
        max_items=resolved_settings.cache_max_items,
        ttl_seconds=resolved_settings.cache_ttl_seconds,
    )
    app.state.github_client_factory = github_client_factory or _default_github_client_factory
    app.state.llm_factory = llm_factory or build_reviewer_llm

    # Override DI dependency when an explicit Settings object is passed (e.g., tests).
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: resolved_settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.allowed_origins,
        allow_origin_regex=resolved_settings.allowed_origin_regex,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )

    @app.middleware("http")
    async def request_context_and_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        raw_request_id = request.headers.get(_REQUEST_ID_HEADER, "").strip()
        request_id = raw_request_id if 1 <= len(raw_request_id) <= 64 else uuid.uuid4().hex
        request.state.request_id = request_id

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:
            duration_ms = int((time.perf_counter() - started) * 1000)
            logger.exception(
                "http.request.failed",
                method=request.method,
                path=request.url.path,
                duration_ms=duration_ms,
            )
            raise

        duration_ms = int((time.perf_counter() - started) * 1000)
        response.headers[_REQUEST_ID_HEADER] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"

        if request.url.path != "/api/health":
            logger.info(
                "http.request.completed",
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=duration_ms,
            )
        structlog.contextvars.clear_contextvars()
        return response

    @app.exception_handler(PRLensError)
    async def handle_prlens_error(request: Request, exc: PRLensError) -> JSONResponse:
        request_id: str | None = getattr(request.state, "request_id", None)
        headers: dict[str, str] = {}
        if exc.retry_after_seconds is not None:
            headers["Retry-After"] = str(exc.retry_after_seconds)
        logger.warning("api.error", code=exc.code.value, status_code=exc.http_status)
        return JSONResponse(
            status_code=exc.http_status,
            content={"error": exc.to_detail(request_id=request_id).model_dump(mode="json")},
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        request_id: str | None = getattr(request.state, "request_id", None)
        first_msg = "Invalid review request payload."
        errors = exc.errors()
        if errors and isinstance(errors[0].get("msg"), str):
            first_msg = errors[0]["msg"]
        detail = ErrorDetail(
            code=ErrorCode.INVALID_REQUEST,
            message=first_msg,
            retryable=False,
            request_id=request_id,
        )
        return JSONResponse(
            status_code=422,
            content={"error": detail.model_dump(mode="json")},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, _exc: Exception) -> JSONResponse:
        request_id: str | None = getattr(request.state, "request_id", None)
        detail = ErrorDetail(
            code=ErrorCode.INTERNAL_ERROR,
            message="An unexpected error occurred. Please retry with the request ID.",
            retryable=False,
            request_id=request_id,
        )
        return JSONResponse(
            status_code=500,
            content={"error": detail.model_dump(mode="json")},
        )

    app.include_router(health_router)
    app.include_router(samples_router)
    app.include_router(reviews_router)
    return app


app = create_app()
