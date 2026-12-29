"""Integration tests for the compiled LangGraph review workflow with deterministic fake LLM."""

from __future__ import annotations

import asyncio
import base64

import httpx
import pytest
from app.config import Settings
from app.graph.state import ReviewGraphDeps
from app.graph.workflow import build_review_graph
from app.observability.errors import ErrorCode, PRLensError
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


class FakeReviewerLLM:
    """Deterministic async fake LLM tracking concurrency and supporting fault injection."""

    def __init__(
        self,
        *,
        fail_files: set[str] | None = None,
        fail_summary: bool = False,
        delay_seconds: float = 0.0,
    ) -> None:
        self._fail_files = fail_files or set()
        self._fail_summary = fail_summary
        self._delay_seconds = delay_seconds
        self.in_flight = 0
        self.max_in_flight = 0
        self.contexts_seen: dict[str, str | None] = {}
        self.calls: list[str] = []

    async def review_file(
        self,
        metadata: PRMetadata,
        parsed_file: ParsedFile,
        *,
        surrounding_context: str | None = None,
    ) -> tuple[FileReviewOutput, TokenUsage]:
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        self.calls.append(parsed_file.path)
        self.contexts_seen[parsed_file.path] = surrounding_context
        try:
            if self._delay_seconds:
                await asyncio.sleep(self._delay_seconds)
            if parsed_file.path in self._fail_files:
                raise ValueError("Simulated schema parse failure")

            # Pick first addition line number so anchor is valid on any parsed file.
            target_line = 1
            for hunk in parsed_file.hunks:
                for ln in hunk.lines:
                    if ln.kind == "addition" and ln.new_line is not None:
                        target_line = ln.new_line
                        break
                else:
                    continue
                break

            findings = [
                FindingDraft(
                    file_path=parsed_file.path,
                    line_start=target_line,
                    line_end=target_line,
                    side="RIGHT",
                    severity="critical",
                    category="security",
                    title=f"Flagged issue in {parsed_file.path}",
                    explanation="Seeded deterministic finding for workflow verification.",
                    suggested_patch="# use parameterized query / safe API",
                    confidence=0.92,
                ),
                # Add a hallucinated line to verify clamping + finding.adjusted emission.
                FindingDraft(
                    file_path=parsed_file.path,
                    line_start=999,
                    line_end=999,
                    side="RIGHT",
                    severity="medium",
                    category="logic",
                    title="Out-of-range finding",
                    explanation="Valid observation with an out-of-range line number.",
                    confidence=0.7,
                ),
            ]
            return (
                FileReviewOutput(file_path=parsed_file.path, findings=findings),
                TokenUsage(input_tokens=100, output_tokens=40, total_tokens=140),
            )
        finally:
            self.in_flight -= 1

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
        if self._fail_summary:
            raise RuntimeError("summary timeout")
        return (
            PRSummaryOutput(
                verdict="REQUEST_CHANGES" if findings else "APPROVE",
                risk_score=88 if findings else 5,
                executive_summary=f"Reviewed {metadata.pr_ref} with {len(findings)} finding(s).",
                top_blockers=["Critical security issue detected"] if findings else [],
                recommended_next_steps=["Apply suggested patches before merging."],
            ),
            TokenUsage(input_tokens=50, output_tokens=20, total_tokens=70),
        )


def _settings(max_concurrency: int = 2) -> Settings:
    return Settings(app_env="test", max_llm_concurrency=max_concurrency)


async def test_sample_pr_workflow_streams_custom_events_end_to_end() -> None:
    fake_llm = FakeReviewerLLM(delay_seconds=0.02)
    deps = ReviewGraphDeps(
        settings=_settings(max_concurrency=1),
        github_client=GitHubClient(),
        llm=fake_llm,
    )
    graph = build_review_graph(deps)

    custom_events = []
    final_state: dict[str, object] = {}

    async for mode, chunk in graph.astream(
        {"run_id": "run-sample-1", "sample_id": "auth-sql-injection"},
        stream_mode=["updates", "custom"],
    ):
        if mode == "custom":
            custom_events.append(chunk)
        elif mode == "updates" and isinstance(chunk, dict):
            for node_update in chunk.values():
                if isinstance(node_update, dict):
                    final_state.update(node_update)

    event_types = [ev.type for ev in custom_events]
    assert "stage.changed" in event_types
    assert "pr.metadata" in event_types
    assert "diff.parsed" in event_types
    assert "file.status" in event_types
    assert "finding.created" in event_types
    assert "finding.adjusted" in event_types
    assert "summary.created" in event_types

    assert fake_llm.max_in_flight == 1
    result = final_state["result"]
    assert result is not None
    assert result.summary.verdict == "REQUEST_CHANGES"
    # 2 reviewable files * (100+40) + summary (50+20) = 350 total tokens
    assert result.token_usage.total_tokens == 350
    assert result.summary.severity_counts["critical"] == 2
    assert result.summary.severity_counts["medium"] == 2


async def test_github_pr_workflow_fetches_high_risk_context_and_isolates_failure() -> None:
    file_source = "import os\n" + "\n".join(f"line_{i} = {i}" for i in range(1, 20))
    encoded = base64.b64encode(file_source.encode("utf-8")).decode("ascii")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/acme/api/pulls/7":
            return httpx.Response(
                200,
                headers={"x-ratelimit-remaining": "4900"},
                json={
                    "title": "Add SQL endpoint",
                    "body": "demo",
                    "user": {"login": "dev"},
                    "base": {"ref": "main"},
                    "head": {"ref": "feat/sql", "sha": "sha999"},
                    "additions": 2,
                    "deletions": 0,
                    "changed_files": 2,
                },
            )
        if request.url.path == "/repos/acme/api/pulls/7/files":
            return httpx.Response(
                200,
                headers={"x-ratelimit-remaining": "4899"},
                json=[
                    {
                        "filename": "app/auth/login.py",
                        "status": "added",
                        "additions": 1,
                        "deletions": 0,
                        "patch": "@@ -0,0 +1,1 @@\n+SELECT * FROM users WHERE email = {e}\n",
                    },
                    {
                        "filename": "app/utils/broken.py",
                        "status": "added",
                        "additions": 1,
                        "deletions": 0,
                        "patch": "@@ -0,0 +1,1 @@\n+x = 1\n",
                    },
                ],
            )
        if "/contents/app/auth/login.py" in request.url.path:
            return httpx.Response(
                200,
                headers={"x-ratelimit-remaining": "4898"},
                json={"size": len(file_source), "encoding": "base64", "content": encoded},
            )
        return httpx.Response(404)

    fake_llm = FakeReviewerLLM(fail_files={"app/utils/broken.py"}, fail_summary=True)
    deps = ReviewGraphDeps(
        settings=_settings(max_concurrency=2),
        github_client=GitHubClient(transport=httpx.MockTransport(handler)),
        llm=fake_llm,
    )
    graph = build_review_graph(deps)

    output = await graph.ainvoke(
        {"run_id": "run-gh-1", "pr_url": "https://github.com/acme/api/pull/7"}
    )
    assert fake_llm.contexts_seen["app/auth/login.py"] is not None
    assert len(output["partial_failures"]) == 1
    assert output["partial_failures"][0].file_path == "app/utils/broken.py"
    result = output["result"]
    assert result.summary.verdict == "REQUEST_CHANGES"
    assert "deterministic scoring" in result.summary.executive_summary.lower()


async def test_empty_diff_after_filtering_raises_pr_empty_diff() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/acme/api/pulls/8":
            return httpx.Response(
                200,
                json={
                    "title": "Bump lockfile",
                    "body": "",
                    "user": {"login": "bot"},
                    "base": {"ref": "main"},
                    "head": {"ref": "deps", "sha": "sha1"},
                    "additions": 100,
                    "deletions": 50,
                    "changed_files": 1,
                },
            )
        return httpx.Response(
            200,
            json=[{"filename": "uv.lock", "status": "modified", "patch": None}],
        )

    deps = ReviewGraphDeps(
        settings=_settings(),
        github_client=GitHubClient(transport=httpx.MockTransport(handler)),
        llm=FakeReviewerLLM(),
    )
    graph = build_review_graph(deps)

    with pytest.raises(PRLensError) as exc_info:
        await graph.ainvoke({"run_id": "run-empty", "pr_url": "https://github.com/acme/api/pull/8"})
    assert exc_info.value.code == ErrorCode.PR_EMPTY_DIFF
