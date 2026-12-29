"""Live Gemini + LangSmith evaluation harness for the 4 curated sample PRs.

Usage (from `backend/` with `GEMINI_API_KEY` set):
    uv run python tests/evals/run_sample_eval.py
"""

from __future__ import annotations

import asyncio
import sys
import uuid
from dataclasses import dataclass

from app.config import get_settings
from app.graph.state import ReviewGraphDeps
from app.graph.workflow import build_review_graph
from app.observability.tracing import build_run_config, configure_langsmith_env
from app.schemas.review import Finding
from app.services.github_client import GitHubClient
from app.services.llm import build_reviewer_llm
from app.services.sample_loader import list_samples, load_sample

_SEVERITY_RANK: dict[str, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "nit": 4,
}


@dataclass
class SampleEvalMetrics:
    sample_id: str
    hints_total: int
    hints_matched: int
    findings_total: int
    anchored_count: int
    clamped_or_dropped: int
    total_tokens: int


def _hint_matches(finding: Finding, file_path: str, category: str, min_severity: str) -> bool:
    if finding.file_path != file_path:
        return False
    if finding.category != category:
        return False
    return _SEVERITY_RANK[finding.severity] <= _SEVERITY_RANK[min_severity]


async def evaluate_all_samples() -> int:
    settings = get_settings()
    if not settings.is_gemini_configured:
        print(
            "ERROR: GEMINI_API_KEY is not configured. Set it in backend/.env or environment.",
            file=sys.stderr,
        )
        return 2

    configure_langsmith_env(settings)
    llm = build_reviewer_llm(settings)
    github_client = GitHubClient()
    deps = ReviewGraphDeps(settings=settings, github_client=github_client, llm=llm)
    graph = build_review_graph(deps)

    results: list[SampleEvalMetrics] = []

    for summary in list_samples():
        loaded = load_sample(summary.id)
        run_id = uuid.uuid4().hex
        config = build_run_config(
            settings,
            run_id=run_id,
            pr_ref=loaded.metadata.pr_ref,
            is_sample=True,
            head_sha=loaded.metadata.head_sha,
        )

        output = await graph.ainvoke(
            {"run_id": run_id, "sample_id": summary.id},
            config=config,
        )
        result = output["result"]
        findings: list[Finding] = result.findings
        adjustments = output.get("finding_adjustments", [])

        matched = sum(
            1
            for hint in loaded.eval_hints
            if any(
                _hint_matches(f, hint.file_path, hint.category, hint.severity_at_least)
                for f in findings
            )
        )
        anchored = sum(1 for f in findings if not f.is_file_level and f.line_start is not None)
        clamped_or_dropped = sum(
            1 for adj in adjustments if adj.action in {"clamped_to_file", "dropped"}
        )

        results.append(
            SampleEvalMetrics(
                sample_id=summary.id,
                hints_total=len(loaded.eval_hints),
                hints_matched=matched,
                findings_total=len(findings),
                anchored_count=anchored,
                clamped_or_dropped=clamped_or_dropped,
                total_tokens=result.token_usage.total_tokens,
            )
        )

    total_hints = sum(r.hints_total for r in results)
    total_matched = sum(r.hints_matched for r in results)
    total_findings = sum(r.findings_total for r in results)
    total_anchored = sum(r.anchored_count for r in results)

    recall = (total_matched / total_hints) if total_hints else 1.0
    anchor_rate = (total_anchored / total_findings) if total_findings else 1.0

    print("Sample ID                    | Hints   | Findings | Anchored | Clamped/Drop | Tokens")
    print("-" * 88)
    for r in results:
        print(
            f"{r.sample_id:<28} | {r.hints_matched}/{r.hints_total:<5} | "
            f"{r.findings_total:<8} | {r.anchored_count:<8} | "
            f"{r.clamped_or_dropped:<12} | {r.total_tokens}"
        )
    print("-" * 88)
    print(f"Overall seeded-bug recall: {recall:.1%} ({total_matched}/{total_hints})")
    print(f"Line-anchor validity:      {anchor_rate:.1%} ({total_anchored}/{total_findings})")

    ok = anchor_rate >= 0.95 and recall >= 0.75
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(evaluate_all_samples()))
