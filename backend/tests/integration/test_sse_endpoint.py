"""Integration tests for POST /api/reviews/stream SSE endpoint and sandbox guardrails."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
from app.config import Settings
from app.main import create_app
from app.schemas.diff import ParsedFile, SkippedFile
from app.schemas.review import (
    FileReviewOutput,
    Finding,
    FindingDraft,
    PRMetadata,
    PRSummaryOutput,
    TokenUsage,
)
from app.services.github_client import GitHubClient
from fastapi.testclient import TestClient


def parse_sse_frames(raw_text: str) -> list[dict[str, Any]]:
    """Parse text/event-stream body into validated frame dicts."""
    frames: list[dict[str, Any]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = ""
        event_id = ""
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.removeprefix("event:").strip()
            elif line.startswith("id:"):
                event_id = line.removeprefix("id:").strip()
            elif line.startswith("data:"):
                data_lines.append(line.removeprefix("data:").strip())
        if data_lines:
            parsed = json.loads("\n".join(data_lines))
            assert parsed["type"] == event_name
            assert parsed["event_id"] == event_id
            frames.append(parsed)
    return frames


class CountingFakeLLM:
    def __init__(
        self, *, delay_seconds: float = 0.0, cancelled_flag: dict[str, bool] | None = None
    ):
        self.delay_seconds = delay_seconds
        self.review_calls = 0
        self.summary_calls = 0
        self.cancelled_flag = cancelled_flag

    async def review_file(
        self,
        metadata: PRMetadata,
        parsed_file: ParsedFile,
        *,
        surrounding_context: str | None = None,
    ) -> tuple[FileReviewOutput, TokenUsage]:
        self.review_calls += 1
        try:
            if self.delay_seconds:
                await asyncio.sleep(self.delay_seconds)
        except asyncio.CancelledError:
            if self.cancelled_flag is not None:
                self.cancelled_flag["cancelled"] = True
            raise

        target_line = 1
        for hunk in parsed_file.hunks:
            for ln in hunk.lines:
                if ln.kind == "addition" and ln.new_line is not None:
                    target_line = ln.new_line
                    break
            else:
                continue
            break

        return (
            FileReviewOutput(
                file_path=parsed_file.path,
                findings=[
                    FindingDraft(
                        file_path=parsed_file.path,
                        line_start=target_line,
                        line_end=target_line,
                        side="RIGHT",
                        severity="high",
                        category="security",
                        title=f"Issue in {parsed_file.path}",
                        explanation="Flagged by fake LLM during SSE integration test.",
                        suggested_patch="# safe replacement",
                        confidence=0.9,
                    )
                ],
            ),
            TokenUsage(input_tokens=60, output_tokens=20, total_tokens=80),
        )

    async def summarize_pr(
        self,
        metadata: PRMetadata,
        findings: list[Finding],
        skipped_files: list[SkippedFile],
        *,
        partial_failures: list[str],
        truncated: bool,
        truncation_reason: str | None,
    ) -> tuple[PRSummaryOutput, TokenUsage]:
        self.summary_calls += 1
        return (
            PRSummaryOutput(
                verdict="REQUEST_CHANGES" if findings else "APPROVE",
                risk_score=80 if findings else 5,
                executive_summary=f"Found {len(findings)} issue(s) in {metadata.pr_ref}.",
                top_blockers=["High severity security flag"] if findings else [],
                recommended_next_steps=["Review and apply patches."],
            ),
            TokenUsage(input_tokens=30, output_tokens=10, total_tokens=40),
        )


def test_sse_stream_sample_pr_headers_ordering_and_cache() -> None:
    fake_llm = CountingFakeLLM()
    settings = Settings(app_env="test", rate_limit_rpm=10, enable_cache=True)
    app = create_app(settings, llm_factory=lambda _s: fake_llm)

    with TestClient(app) as client:
        resp = client.post(
            "/api/reviews/stream",
            json={"sample_id": "ssrf-path-traversal"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        assert resp.headers["cache-control"] == "no-cache"
        assert resp.headers["x-accel-buffering"] == "no"
        assert resp.headers["x-request-id"]

        frames = parse_sse_frames(resp.text)
        types = [f["type"] for f in frames]
        assert types[0] == "run.started"
        assert frames[0]["payload"]["cache_hit"] is False
        assert "pr.metadata" in types
        assert "diff.parsed" in types
        assert "file.status" in types
        assert "finding.created" in types
        assert "summary.created" in types
        assert types[-1] == "run.completed"
        assert frames[-1]["payload"]["cache_hit"] is False
        first_calls = fake_llm.review_calls
        assert first_calls == 2

        # Second call hits cache with zero additional LLM invocations.
        cached_resp = client.post(
            "/api/reviews/stream",
            json={"sample_id": "ssrf-path-traversal"},
        )
        assert cached_resp.status_code == 200
        cached_frames = parse_sse_frames(cached_resp.text)
        assert cached_frames[0]["payload"]["cache_hit"] is True
        assert cached_frames[-1]["payload"]["cache_hit"] is True
        assert fake_llm.review_calls == first_calls

        # skip_cache=True forces a fresh review.
        fresh_resp = client.post(
            "/api/reviews/stream",
            json={"sample_id": "ssrf-path-traversal", "skip_cache": True},
        )
        fresh_frames = parse_sse_frames(fresh_resp.text)
        assert fresh_frames[0]["payload"]["cache_hit"] is False
        assert fake_llm.review_calls == first_calls * 2


def test_sse_live_github_pr_cache_hit_skips_llm_after_sha_check() -> None:
    meta_calls = {"count": 0}
    files_calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/acme/web/pulls/5":
            meta_calls["count"] += 1
            return httpx.Response(
                200,
                json={
                    "title": "Demo PR",
                    "body": "",
                    "user": {"login": "octocat"},
                    "base": {"ref": "main"},
                    "head": {"ref": "feat", "sha": "sha-abc"},
                    "additions": 1,
                    "deletions": 0,
                    "changed_files": 1,
                },
            )
        if request.url.path == "/repos/acme/web/pulls/5/files":
            files_calls["count"] += 1
            return httpx.Response(
                200,
                json=[
                    {
                        "filename": "app/main.py",
                        "status": "added",
                        "additions": 1,
                        "deletions": 0,
                        "patch": "@@ -0,0 +1,1 @@\n+x = 1\n",
                    }
                ],
            )
        return httpx.Response(404)

    fake_llm = CountingFakeLLM()
    settings = Settings(app_env="test", rate_limit_rpm=10, enable_cache=True)
    app = create_app(
        settings,
        github_client_factory=lambda _s: GitHubClient(transport=httpx.MockTransport(handler)),
        llm_factory=lambda _s: fake_llm,
    )

    with TestClient(app) as client:
        r1 = client.post(
            "/api/reviews/stream",
            json={"pr_url": "https://github.com/acme/web/pull/5"},
        )
        assert r1.status_code == 200
        f1 = parse_sse_frames(r1.text)
        assert f1[0]["payload"]["cache_hit"] is False
        assert fake_llm.review_calls == 1
        assert meta_calls["count"] == 1
        assert files_calls["count"] == 1

        r2 = client.post(
            "/api/reviews/stream",
            json={"pr_url": "https://github.com/acme/web/pull/5"},
        )
        assert r2.status_code == 200
        f2 = parse_sse_frames(r2.text)
        assert f2[0]["payload"]["cache_hit"] is True
        assert fake_llm.review_calls == 1
        assert meta_calls["count"] == 2
        assert files_calls["count"] == 1


def test_prestream_validation_404_and_rate_limit_429() -> None:
    settings = Settings(app_env="test", rate_limit_rpm=1)
    app = create_app(settings, llm_factory=lambda _s: CountingFakeLLM())

    with TestClient(app) as client:
        # Rate limiter allows 1 valid call, then blocks the next with 429 + Retry-After.
        bad_payload = client.post(
            "/api/reviews/stream", json={"pr_url": "https://evil.com/a/b/pull/1"}
        )
        assert bad_payload.status_code == 422

        extra_field = client.post(
            "/api/reviews/stream",
            json={"sample_id": "ssrf-path-traversal", "unexpected": True},
        )
        assert extra_field.status_code == 422

        missing_sample = client.post("/api/reviews/stream", json={"sample_id": "no-such-sample"})
        assert missing_sample.status_code == 404
        assert missing_sample.json()["error"]["code"] == "PR_NOT_FOUND"

        rate_limited = client.post("/api/reviews/stream", json={"sample_id": "ssrf-path-traversal"})
        assert rate_limited.status_code == 429
        assert rate_limited.json()["error"]["code"] == "APP_RATE_LIMITED"
        assert int(rate_limited.headers["retry-after"]) >= 1


def test_sse_emits_heartbeats_and_midstream_errors() -> None:
    slow_llm = CountingFakeLLM(delay_seconds=0.18)
    hb_settings = Settings(
        app_env="test",
        sse_heartbeat_seconds=0.05,
        review_timeout_seconds=10,
        rate_limit_rpm=10,
    )
    app = create_app(hb_settings, llm_factory=lambda _s: slow_llm)

    with TestClient(app) as client:
        resp = client.post("/api/reviews/stream", json={"sample_id": "ssrf-path-traversal"})
        frames = parse_sse_frames(resp.text)
        assert any(f["type"] == "ping" for f in frames)
        assert frames[-1]["type"] == "run.completed"

    # Mid-stream error when GitHub returns 404.
    gh_404_app = create_app(
        Settings(app_env="test", rate_limit_rpm=10),
        github_client_factory=lambda _s: GitHubClient(
            transport=httpx.MockTransport(lambda _r: httpx.Response(404))
        ),
        llm_factory=lambda _s: CountingFakeLLM(),
    )
    with TestClient(gh_404_app) as client:
        err_resp = client.post(
            "/api/reviews/stream",
            json={"pr_url": "https://github.com/acme/private/pull/99"},
        )
        assert err_resp.status_code == 200
        err_frames = parse_sse_frames(err_resp.text)
        assert err_frames[-1]["type"] == "run.error"
        assert err_frames[-1]["payload"]["code"] == "PR_NOT_FOUND"


def test_sse_deadline_timeout_cancels_producer() -> None:
    cancelled = {"cancelled": False}
    hanging_llm = CountingFakeLLM(delay_seconds=5.0, cancelled_flag=cancelled)
    settings = Settings(
        app_env="test",
        sse_heartbeat_seconds=0.05,
        review_timeout_seconds=10,  # overridden below via monkeypatch for fast test
        rate_limit_rpm=10,
    )
    # Bypass Field(ge=10) only in test via model_construct to trigger deadline quickly.
    fast_timeout_settings = settings.model_copy(update={"review_timeout_seconds": 0.15})
    app = create_app(fast_timeout_settings, llm_factory=lambda _s: hanging_llm)

    with TestClient(app) as client:
        resp = client.post("/api/reviews/stream", json={"sample_id": "ssrf-path-traversal"})
        assert resp.status_code == 200
        frames = parse_sse_frames(resp.text)
        assert frames[-1]["type"] == "run.error"
        assert frames[-1]["payload"]["code"] == "REVIEW_TIMEOUT"
        assert cancelled["cancelled"] is True
