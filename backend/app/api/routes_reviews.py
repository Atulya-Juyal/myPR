"""SSE streaming review endpoint with guardrails, heartbeats, caching, and cancellation."""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

import structlog
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.api.deps_auth import resolve_optional_session
from app.config import Settings
from app.graph.state import ReviewGraphDeps
from app.graph.workflow import build_review_graph
from app.observability.errors import ErrorCode, PRLensError
from app.observability.logging import get_logger
from app.observability.tracing import build_run_config, build_trace_url
from app.schemas.diff import ParsedFile, SkippedFile
from app.schemas.events import (
    DiffParsedEvent,
    DiffParsedPayload,
    FindingCreatedEvent,
    PingEvent,
    PingPayload,
    PrMetadataEvent,
    RunCompletedEvent,
    RunCompletedPayload,
    RunErrorEvent,
    RunErrorPayload,
    RunStartedEvent,
    RunStartedPayload,
    StageChangedEvent,
    StageChangedPayload,
    SummaryCreatedEvent,
)
from app.schemas.request import ReviewRequest, parse_github_pr_url
from app.schemas.review import PRMetadata
from app.services.cache import CachedReviewEntry, ReviewCache, make_review_cache_key
from app.services.github_client import GitHubClient
from app.services.llm import ReviewerLLM
from app.services.rate_limiter import SlidingWindowRateLimiter, extract_client_ip
from app.services.sample_loader import load_sample

router = APIRouter(prefix="/api", tags=["reviews"])
logger = get_logger(__name__)

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def format_sse_event(event: Any) -> str:
    """Serialize a Pydantic SSE event model to standard text/event-stream wire format."""
    data = event.model_dump_json()
    return f"id: {event.event_id}\nevent: {event.type}\ndata: {data}\n\n"


def _event_id() -> str:
    return uuid.uuid4().hex


def _replay_cached_events(
    *,
    run_id: str,
    entry: CachedReviewEntry,
    pr_ref: str,
    is_sample: bool,
    prompt_version: str,
    trace_url: str | None,
    duration_ms: int,
) -> list[Any]:
    events: list[Any] = [
        RunStartedEvent(
            event_id=_event_id(),
            run_id=run_id,
            payload=RunStartedPayload(
                pr_ref=pr_ref,
                is_sample=is_sample,
                cache_hit=True,
                prompt_version=prompt_version,
                trace_url=trace_url,
            ),
        ),
        PrMetadataEvent(
            event_id=_event_id(),
            run_id=run_id,
            payload=entry.result.metadata,
        ),
        DiffParsedEvent(
            event_id=_event_id(),
            run_id=run_id,
            payload=DiffParsedPayload(
                files=entry.parsed_files,
                skipped_files=entry.skipped_files,
                truncated=entry.truncated,
                truncation_reason=entry.truncation_reason,
            ),
        ),
    ]
    for finding in entry.result.findings:
        events.append(FindingCreatedEvent(event_id=_event_id(), run_id=run_id, payload=finding))
    events.append(
        SummaryCreatedEvent(
            event_id=_event_id(),
            run_id=run_id,
            payload=entry.result.summary,
        )
    )
    events.append(
        StageChangedEvent(
            event_id=_event_id(),
            run_id=run_id,
            payload=StageChangedPayload(
                stage="completed", label="Review complete", progress_pct=100
            ),
        )
    )
    events.append(
        RunCompletedEvent(
            event_id=_event_id(),
            run_id=run_id,
            payload=RunCompletedPayload(
                duration_ms=duration_ms,
                files_reviewed=len(entry.parsed_files),
                files_skipped=len(entry.skipped_files),
                findings_count=len(entry.result.findings),
                dropped_invalid_anchors=0,
                partial_failures=0,
                token_usage=entry.result.token_usage,
                cache_hit=True,
            ),
        )
    )
    return events


@router.post("/reviews/stream")
async def stream_review(body: ReviewRequest, request: Request) -> StreamingResponse:
    """Stream a live, line-by-line AI code review over Server-Sent Events (SSE)."""
    app_state = request.app.state
    settings: Settings = app_state.settings
    rate_limiter: SlidingWindowRateLimiter = app_state.rate_limiter
    cache: ReviewCache = app_state.review_cache
    github_client_factory: Callable[[Settings], GitHubClient] = app_state.github_client_factory
    llm_factory: Callable[[Settings], ReviewerLLM] = app_state.llm_factory
    heartbeat_seconds: float = settings.sse_heartbeat_seconds

    # Pre-stream guardrails (return proper HTTP status codes before flushing SSE 200).
    client_ip = extract_client_ip(request, trusted_proxy_hops=settings.trusted_proxy_hops)
    allowed, retry_after = rate_limiter.check(client_ip)
    if not allowed:
        raise PRLensError(ErrorCode.APP_RATE_LIMITED, retry_after_seconds=retry_after)

    is_sample = body.sample_id is not None
    parsed_url = parse_github_pr_url(body.pr_url) if body.pr_url is not None else None
    pr_ref = f"sample:{body.sample_id}" if is_sample else (parsed_url.pr_ref if parsed_url else "")
    sample_cache_entry: CachedReviewEntry | None = None

    # Scope cache and GitHub API auth to the signed-in user when present (never leaks private PRs).
    session = None if is_sample else await resolve_optional_session(request)
    cache_scope = f"user:{session.user.id}" if session is not None else "public"
    user_access_token = session.access_token if session is not None else None
    has_custom_gh_factory = bool(getattr(app_state, "has_custom_github_client_factory", False))

    if body.sample_id is not None:
        loaded_sample = load_sample(body.sample_id)  # Raises HTTP 404 if unknown sample_id.
        pr_ref = loaded_sample.metadata.pr_ref
        if not body.skip_cache:
            key = make_review_cache_key(
                pr_ref=loaded_sample.metadata.pr_ref,
                head_sha=loaded_sample.metadata.head_sha,
                prompt_version=settings.prompt_version,
                scope="public",
            )
            sample_cache_entry = cache.get(key)

    run_id = uuid.uuid4().hex
    request_id: str | None = getattr(request.state, "request_id", None)
    trace_url = build_trace_url(run_id, settings)

    async def event_stream() -> AsyncIterator[str]:
        started = time.perf_counter()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            run_id=run_id,
            pr_ref=pr_ref,
            is_sample=is_sample,
        )

        # Fast path: instant replay for cached sample PRs.
        if sample_cache_entry is not None:
            duration_ms = int((time.perf_counter() - started) * 1000)
            logger.info(
                "review.completed",
                cache_hit=True,
                duration_ms=duration_ms,
                files_reviewed=len(sample_cache_entry.parsed_files),
                files_skipped=len(sample_cache_entry.skipped_files),
                findings_count=len(sample_cache_entry.result.findings),
                abort_reason=None,
            )
            for ev in _replay_cached_events(
                run_id=run_id,
                entry=sample_cache_entry,
                pr_ref=pr_ref,
                is_sample=True,
                prompt_version=settings.prompt_version,
                trace_url=trace_url,
                duration_ms=duration_ms,
            ):
                yield format_sse_event(ev)
            return

        queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()

        async def produce() -> None:
            try:
                if user_access_token and not has_custom_gh_factory:
                    github_client = GitHubClient(
                        token=user_access_token,
                        base_url=settings.github_api_base_url,
                    )
                else:
                    github_client = github_client_factory(settings)
                prefetched_metadata: PRMetadata | None = None

                # For live GitHub PRs, probe metadata first so we can hit cache by head_sha
                # without running the LLM or fetching all file diffs again.
                if parsed_url is not None and cache.enabled and not body.skip_cache:
                    prefetched_metadata = await github_client.fetch_pr_metadata(parsed_url)
                    cache_key = make_review_cache_key(
                        pr_ref=prefetched_metadata.pr_ref,
                        head_sha=prefetched_metadata.head_sha,
                        prompt_version=settings.prompt_version,
                        scope=cache_scope,
                    )
                    cached_live = cache.get(cache_key)
                    if cached_live is not None:
                        await queue.put(("cache_hit", cached_live))
                        return

                llm = llm_factory(settings)
                deps = ReviewGraphDeps(
                    settings=settings,
                    github_client=github_client,
                    llm=llm,
                )
                graph = build_review_graph(deps)

                await queue.put(
                    (
                        "event",
                        RunStartedEvent(
                            event_id=_event_id(),
                            run_id=run_id,
                            payload=RunStartedPayload(
                                pr_ref=pr_ref,
                                is_sample=is_sample,
                                cache_hit=False,
                                prompt_version=settings.prompt_version,
                                trace_url=trace_url,
                            ),
                        ),
                    )
                )

                initial_state: dict[str, Any] = {
                    "run_id": run_id,
                    "pr_url": body.pr_url,
                    "sample_id": body.sample_id,
                }
                if prefetched_metadata is not None:
                    initial_state["metadata"] = prefetched_metadata

                run_config = build_run_config(
                    settings,
                    run_id=run_id,
                    pr_ref=pr_ref,
                    is_sample=is_sample,
                    head_sha=prefetched_metadata.head_sha if prefetched_metadata else None,
                )

                final_state: dict[str, Any] = {}
                async for mode, chunk in graph.astream(
                    initial_state,
                    config=run_config,
                    stream_mode=["updates", "custom"],
                ):
                    if mode == "custom":
                        await queue.put(("event", chunk))
                    elif mode == "updates" and isinstance(chunk, dict):
                        for node_update in chunk.values():
                            if isinstance(node_update, dict):
                                final_state.update(node_update)

                await queue.put(("done", final_state))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                await queue.put(("error", exc))

        producer_task = asyncio.create_task(produce())
        deadline = time.monotonic() + settings.review_timeout_seconds
        abort_reason: str | None = None

        try:
            while True:
                if await request.is_disconnected():
                    abort_reason = "client_disconnect"
                    producer_task.cancel()
                    logger.info("review.aborted", abort_reason=abort_reason)
                    return

                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    abort_reason = "review_timeout"
                    producer_task.cancel()
                    logger.warning("review.aborted", abort_reason=abort_reason)
                    yield format_sse_event(
                        RunErrorEvent(
                            event_id=_event_id(),
                            run_id=run_id,
                            payload=RunErrorPayload(
                                code=ErrorCode.REVIEW_TIMEOUT,
                                message=(
                                    "The review exceeded the maximum allowed execution time. "
                                    "Findings already streamed remain visible."
                                ),
                                retryable=True,
                            ),
                        )
                    )
                    return

                wait_timeout = min(heartbeat_seconds, remaining)
                try:
                    kind, payload = await asyncio.wait_for(queue.get(), timeout=wait_timeout)
                except TimeoutError:
                    yield format_sse_event(
                        PingEvent(
                            event_id=_event_id(),
                            run_id=run_id,
                            payload=PingPayload(ts=int(time.time())),
                        )
                    )
                    continue

                if kind == "event":
                    yield format_sse_event(payload)
                    continue

                duration_ms = int((time.perf_counter() - started) * 1000)

                if kind == "cache_hit":
                    cached_entry: CachedReviewEntry = payload
                    logger.info(
                        "review.completed",
                        cache_hit=True,
                        duration_ms=duration_ms,
                        files_reviewed=len(cached_entry.parsed_files),
                        files_skipped=len(cached_entry.skipped_files),
                        findings_count=len(cached_entry.result.findings),
                        abort_reason=None,
                    )
                    for ev in _replay_cached_events(
                        run_id=run_id,
                        entry=cached_entry,
                        pr_ref=cached_entry.result.metadata.pr_ref,
                        is_sample=False,
                        prompt_version=settings.prompt_version,
                        trace_url=trace_url,
                        duration_ms=duration_ms,
                    ):
                        yield format_sse_event(ev)
                    return

                if kind == "error":
                    exc: Exception = payload
                    if isinstance(exc, PRLensError):
                        err_code = exc.code
                        err_msg = exc.message
                        retryable = exc.retryable
                        retry_after_sec = exc.retry_after_seconds
                        logger.warning(
                            "review.failed",
                            error_code=err_code.value,
                            duration_ms=duration_ms,
                        )
                    else:
                        err_code = ErrorCode.INTERNAL_ERROR
                        err_msg = "An unexpected error occurred while running the review."
                        retryable = False
                        retry_after_sec = None
                        logger.exception("review.failed.unexpected", duration_ms=duration_ms)

                    yield format_sse_event(
                        RunErrorEvent(
                            event_id=_event_id(),
                            run_id=run_id,
                            payload=RunErrorPayload(
                                code=err_code,
                                message=err_msg,
                                retryable=retryable,
                                retry_after_seconds=retry_after_sec,
                            ),
                        )
                    )
                    return

                if kind == "done":
                    final_state: dict[str, Any] = payload
                    result = final_state.get("result")
                    parsed_files: list[ParsedFile] = list(final_state.get("parsed_files", []))
                    skipped_files: list[SkippedFile] = list(final_state.get("skipped_files", []))
                    adjustments = list(final_state.get("finding_adjustments", []))
                    partial_failures = list(final_state.get("partial_failures", []))
                    dropped_count = sum(
                        1 for adj in adjustments if adj.action in {"clamped_to_file", "dropped"}
                    )
                    files_reviewed = int(final_state.get("files_reviewed_count", 0))

                    if result is not None:
                        result_scope = "public" if is_sample else cache_scope
                        cache_key = make_review_cache_key(
                            pr_ref=result.metadata.pr_ref,
                            head_sha=result.metadata.head_sha,
                            prompt_version=settings.prompt_version,
                            scope=result_scope,
                        )
                        cache.set(
                            cache_key,
                            CachedReviewEntry(
                                result=result,
                                parsed_files=parsed_files,
                                skipped_files=skipped_files,
                                truncated=bool(final_state.get("truncated", False)),
                                truncation_reason=final_state.get("truncation_reason"),
                            ),
                        )

                    yield format_sse_event(
                        StageChangedEvent(
                            event_id=_event_id(),
                            run_id=run_id,
                            payload=StageChangedPayload(
                                stage="completed",
                                label="Review complete",
                                progress_pct=100,
                            ),
                        )
                    )

                    token_usage = result.token_usage if result is not None else None
                    findings_count = len(result.findings) if result is not None else 0
                    completed_payload = RunCompletedPayload(
                        duration_ms=duration_ms,
                        files_reviewed=files_reviewed,
                        files_skipped=len(skipped_files),
                        findings_count=findings_count,
                        dropped_invalid_anchors=dropped_count,
                        partial_failures=len(partial_failures),
                        cache_hit=False,
                        **({"token_usage": token_usage} if token_usage is not None else {}),
                    )
                    yield format_sse_event(
                        RunCompletedEvent(
                            event_id=_event_id(),
                            run_id=run_id,
                            payload=completed_payload,
                        )
                    )

                    logger.info(
                        "review.completed",
                        cache_hit=False,
                        duration_ms=duration_ms,
                        files_reviewed=files_reviewed,
                        files_skipped=len(skipped_files),
                        findings_count=findings_count,
                        dropped_invalid_anchors=dropped_count,
                        partial_failures=len(partial_failures),
                        input_tokens=completed_payload.token_usage.input_tokens,
                        output_tokens=completed_payload.token_usage.output_tokens,
                        total_tokens=completed_payload.token_usage.total_tokens,
                        abort_reason=None,
                    )
                    return
        except asyncio.CancelledError:
            abort_reason = abort_reason or "client_disconnect"
            producer_task.cancel()
            logger.info("review.aborted", abort_reason=abort_reason)
            raise
        finally:
            if not producer_task.done():
                producer_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await producer_task
            structlog.contextvars.clear_contextvars()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )
