"""LangGraph node implementations and deterministic finding verification helpers."""

from __future__ import annotations

import asyncio
import hashlib
import time
import uuid
from collections import Counter
from typing import Any, Literal

from langgraph.config import get_stream_writer
from langgraph.types import Send

from app.graph.state import FileAnalysisInput, FileFailure, ReviewGraphDeps, ReviewState
from app.observability.errors import ErrorCode, PRLensError
from app.observability.logging import get_logger
from app.schemas.diff import ParsedFile
from app.schemas.events import (
    DiffParsedEvent,
    DiffParsedPayload,
    FileStatusEvent,
    FileStatusPayload,
    FindingAdjustedEvent,
    FindingAdjustedPayload,
    FindingCreatedEvent,
    PipelineStage,
    PrMetadataEvent,
    StageChangedEvent,
    StageChangedPayload,
    SummaryCreatedEvent,
)
from app.schemas.request import parse_github_pr_url
from app.schemas.review import (
    Category,
    Finding,
    FindingDraft,
    PRMetadata,
    PRSummary,
    PRSummaryOutput,
    ReviewResult,
    ReviewVerdict,
    Severity,
    TokenUsage,
)
from app.services.file_filter import triage_pr_files
from app.services.llm import classify_llm_error, sum_token_usage
from app.services.sample_loader import load_sample

logger = get_logger(__name__)

_SEVERITY_RANK: dict[Severity, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "nit": 4,
}
_MIN_CONFIDENCE_TO_CLAMP = 0.35
_MAX_CONTEXT_CHARS = 8_000


def _emit(event_model: Any) -> None:
    """Emit a custom SSE event via LangGraph's stream writer when streaming is active."""
    try:
        writer = get_stream_writer()
        writer(event_model)
    except RuntimeError:
        # Graph invoked directly (e.g. ainvoke) without a custom stream consumer.
        return


def _next_event_id() -> str:
    return uuid.uuid4().hex


def _emit_stage(run_id: str, stage: PipelineStage, label: str, progress_pct: int) -> None:
    _emit(
        StageChangedEvent(
            event_id=_next_event_id(),
            run_id=run_id,
            payload=StageChangedPayload(stage=stage, label=label, progress_pct=progress_pct),
        )
    )


def _valid_lines_for_file(parsed_file: ParsedFile) -> tuple[dict[int, str], dict[int, str]]:
    """Return `{line_no: content}` maps for RIGHT (add/context) and LEFT (del/context) sides."""
    right_lines: dict[int, str] = {}
    left_lines: dict[int, str] = {}
    for hunk in parsed_file.hunks:
        for line in hunk.lines:
            if line.kind in {"addition", "context"} and line.new_line is not None:
                right_lines[line.new_line] = line.content
            if line.kind in {"deletion", "context"} and line.old_line is not None:
                left_lines[line.old_line] = line.content
    return right_lines, left_lines


def _normalize_patch(
    suggested_patch: str | None,
    *,
    target_lines: dict[int, str],
    line_start: int | None,
    line_end: int | None,
) -> str | None:
    """Drop empty or no-op suggested patches that match the original diff lines verbatim."""
    if suggested_patch is None:
        return None
    stripped = suggested_patch.strip()
    if not stripped:
        return None
    if line_start is not None and line_end is not None:
        originals = [
            target_lines[num] for num in range(line_start, line_end + 1) if num in target_lines
        ]
        if originals and "\n".join(originals).strip() == stripped:
            return None
    return suggested_patch.rstrip("\n")


def _make_finding_id(draft: FindingDraft, line_start: int | None, line_end: int | None) -> str:
    raw = f"{draft.file_path}:{draft.side}:{line_start}:{line_end}:{draft.category}:{draft.title}"
    return f"f_{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:12]}"


def verify_file_findings(
    drafts: list[FindingDraft],
    parsed_file: ParsedFile,
) -> tuple[list[Finding], list[FindingAdjustedPayload]]:
    """Verify LLM findings against real parsed diff hunks, clamping or dropping hallucinations."""
    right_lines, left_lines = _valid_lines_for_file(parsed_file)
    verified: list[Finding] = []
    adjustments: list[FindingAdjustedPayload] = []

    for draft in drafts:
        start = min(draft.line_start, draft.line_end)
        end = max(draft.line_start, draft.line_end)
        target_lines = right_lines if draft.side == "RIGHT" else left_lines

        valid_range = all(line_no in target_lines for line_no in range(start, end + 1))
        line_start: int | None
        line_end: int | None
        is_file_level: bool

        if valid_range:
            line_start = start
            line_end = end
            is_file_level = False
        else:
            if draft.confidence < _MIN_CONFIDENCE_TO_CLAMP:
                adjustments.append(
                    FindingAdjustedPayload(
                        file_path=parsed_file.path,
                        action="dropped",
                        reason=(
                            f"Dropped low-confidence finding with invalid line anchor "
                            f"{draft.side} {start}-{end}."
                        ),
                    )
                )
                continue
            line_start = None
            line_end = None
            is_file_level = True
            adjustments.append(
                FindingAdjustedPayload(
                    file_path=parsed_file.path,
                    action="clamped_to_file",
                    reason=(
                        f"Line anchor {draft.side} {start}-{end} was outside parsed hunks; "
                        "converted to file-level comment."
                    ),
                )
            )

        cleaned_patch = _normalize_patch(
            draft.suggested_patch,
            target_lines=target_lines,
            line_start=line_start,
            line_end=line_end,
        )

        verified.append(
            Finding(
                id=_make_finding_id(draft, line_start, line_end),
                file_path=parsed_file.path,
                hunk_header=draft.hunk_header,
                line_start=line_start,
                line_end=line_end,
                side=draft.side,
                severity=draft.severity,
                category=draft.category,
                title=draft.title.strip(),
                explanation=draft.explanation.strip(),
                evidence_snippet=draft.evidence_snippet.strip(),
                suggested_patch=cleaned_patch,
                confidence=draft.confidence,
                is_file_level=is_file_level,
            )
        )

    return verified, adjustments


def _findings_overlap(a: Finding, b: Finding) -> bool:
    if a.file_path != b.file_path or a.side != b.side:
        return False
    if a.is_file_level or b.is_file_level:
        return a.title.lower() == b.title.lower()
    if a.line_start is None or a.line_end is None or b.line_start is None or b.line_end is None:
        return False
    lines_overlap = a.line_start <= b.line_end and b.line_start <= a.line_end
    same_topic = a.category == b.category or a.title.lower() == b.title.lower()
    return lines_overlap and same_topic


def deduplicate_and_sort_findings(
    findings: list[Finding],
) -> tuple[list[Finding], list[FindingAdjustedPayload]]:
    """Deduplicate overlapping findings keeping highest severity/confidence, then sort."""
    ranked = sorted(
        findings,
        key=lambda f: (
            _SEVERITY_RANK[f.severity],
            -f.confidence,
            f.file_path,
            f.line_start if f.line_start is not None else 0,
            f.id,
        ),
    )

    kept: list[Finding] = []
    adjustments: list[FindingAdjustedPayload] = []

    for candidate in ranked:
        if any(_findings_overlap(existing, candidate) for existing in kept):
            adjustments.append(
                FindingAdjustedPayload(
                    file_path=candidate.file_path,
                    action="deduplicated",
                    reason=f"Merged duplicate/overlapping finding '{candidate.title}'.",
                )
            )
            continue
        kept.append(candidate)

    kept.sort(
        key=lambda f: (
            _SEVERITY_RANK[f.severity],
            f.file_path,
            f.line_start if f.line_start is not None else 0,
            f.id,
        )
    )
    return kept, adjustments


def _extract_context_window(file_content: str, parsed_file: ParsedFile) -> str:
    """Slice a bounded line window around the modified hunks for context enrichment."""
    all_lines = file_content.splitlines()
    if not all_lines:
        return ""
    interesting: set[int] = set()
    pad = 20
    for hunk in parsed_file.hunks:
        start = max(1, hunk.new_start - pad)
        end = min(len(all_lines), hunk.new_start + max(1, hunk.new_count) + pad)
        interesting.update(range(start, end + 1))

    snippet_lines = [f"{ln:>4} | {all_lines[ln - 1]}" for ln in sorted(interesting)]
    joined = "\n".join(snippet_lines)
    if len(joined) > _MAX_CONTEXT_CHARS:
        return joined[:_MAX_CONTEXT_CHARS] + "\n... [context truncated]"
    return joined


def _fallback_summary(
    severity_counts: dict[Severity, int],
    partial_failures: list[FileFailure],
    truncated: bool,
) -> PRSummaryOutput:
    crit = severity_counts.get("critical", 0)
    high = severity_counts.get("high", 0)
    total = sum(severity_counts.values())

    verdict: ReviewVerdict
    if crit > 0 or high >= 2:
        verdict = "REQUEST_CHANGES"
    elif total > 0 or partial_failures or truncated:
        verdict = "COMMENT"
    else:
        verdict = "APPROVE"

    score = min(100, crit * 35 + high * 20 + severity_counts.get("medium", 0) * 10 + 5)
    if total == 0 and not partial_failures:
        score = 5

    notes = []
    if partial_failures:
        notes.append(f"{len(partial_failures)} file(s) could not be fully analyzed")
    if truncated:
        notes.append("diff was partially reviewed due to sandbox limits")
    suffix = f" Coverage note: {'; '.join(notes)}." if notes else ""

    return PRSummaryOutput(
        verdict=verdict,
        risk_score=score,
        executive_summary=(
            f"Automated synthesis fell back to deterministic scoring after reviewing {total} "
            f"verified finding(s) ({crit} critical, {high} high).{suffix}"
        ),
        top_blockers=[f"{crit} critical issue(s) detected"] if crit else [],
        recommended_next_steps=["Review each flagged inline finding and suggested patch."],
    )


def create_graph_nodes(deps: ReviewGraphDeps) -> dict[str, Any]:
    """Build node callables bound to injected deps, concurrency semaphore, and fetch budget."""
    semaphore = asyncio.Semaphore(deps.settings.max_llm_concurrency)
    context_budget_lock = asyncio.Lock()
    context_fetches_used = 0

    async def parse_and_validate(state: ReviewState) -> dict[str, Any]:
        run_id = state["run_id"]
        _emit_stage(run_id, "validating", "Validating pull request input", 5)

        pr_url = state.get("pr_url")
        sample_id = state.get("sample_id")
        if bool(pr_url) == bool(sample_id):
            raise PRLensError(
                ErrorCode.INVALID_REQUEST,
                "Provide exactly one of 'pr_url' or 'sample_id'.",
            )

        if pr_url is not None:
            parsed = parse_github_pr_url(pr_url)
            return {"parsed_url": parsed}

        return {"parsed_url": None}

    def route_source(state: ReviewState) -> Literal["fetch_pr_data", "load_sample_fixture"]:
        return "fetch_pr_data" if state.get("parsed_url") is not None else "load_sample_fixture"

    async def fetch_pr_data(state: ReviewState) -> dict[str, Any]:
        run_id = state["run_id"]
        parsed_url = state["parsed_url"]
        assert parsed_url is not None
        existing_meta = state.get("metadata")
        if existing_meta is not None:
            raw_files = await deps.github_client.fetch_pr_files(parsed_url)
            _emit(PrMetadataEvent(event_id=_next_event_id(), run_id=run_id, payload=existing_meta))
            return {"metadata": existing_meta, "raw_files": raw_files}

        _emit_stage(run_id, "fetching", f"Fetching {parsed_url.pr_ref} from GitHub", 18)

        metadata, raw_files = await deps.github_client.fetch_pr(parsed_url)
        _emit(PrMetadataEvent(event_id=_next_event_id(), run_id=run_id, payload=metadata))
        return {"metadata": metadata, "raw_files": raw_files}

    async def load_sample_fixture(state: ReviewState) -> dict[str, Any]:
        run_id = state["run_id"]
        sample_id = state.get("sample_id") or ""
        _emit_stage(run_id, "fetching", f"Loading curated sample '{sample_id}'", 18)

        loaded = load_sample(sample_id)
        _emit(PrMetadataEvent(event_id=_next_event_id(), run_id=run_id, payload=loaded.metadata))
        return {"metadata": loaded.metadata, "raw_files": loaded.files}

    async def triage_and_plan(state: ReviewState) -> dict[str, Any]:
        run_id = state["run_id"]
        _emit_stage(run_id, "triaging", "Parsing diffs and ranking risk", 32)

        triage = triage_pr_files(
            state["raw_files"],
            max_files=deps.settings.max_files_per_pr,
            max_diff_bytes=deps.settings.max_diff_bytes,
            max_lines_per_file=deps.settings.max_lines_per_file,
        )

        _emit(
            DiffParsedEvent(
                event_id=_next_event_id(),
                run_id=run_id,
                payload=DiffParsedPayload(
                    files=triage.files,
                    skipped_files=triage.skipped_files,
                    truncated=triage.truncated,
                    truncation_reason=triage.truncation_reason,
                ),
            )
        )

        if not triage.files:
            raise PRLensError(
                ErrorCode.PR_EMPTY_DIFF,
                "No reviewable text diff files remained after filtering binaries and lockfiles.",
            )

        for skipped in triage.skipped_files:
            _emit(
                FileStatusEvent(
                    event_id=_next_event_id(),
                    run_id=run_id,
                    payload=FileStatusPayload(
                        file_path=skipped.path,
                        status="skipped",
                        findings_count=0,
                        error_message=skipped.reason,
                    ),
                )
            )

        _emit_stage(
            run_id,
            "analyzing",
            f"Analyzing {len(triage.files)} file(s) with {deps.settings.gemini_model}",
            45,
        )
        return {
            "parsed_files": triage.files,
            "skipped_files": triage.skipped_files,
            "truncated": triage.truncated,
            "truncation_reason": triage.truncation_reason,
            "total_patch_bytes": triage.total_patch_bytes,
        }

    def route_after_triage(state: ReviewState) -> list[Send]:
        metadata = state["metadata"]
        parsed_url = state.get("parsed_url")
        run_id = state["run_id"]
        return [
            Send(
                "analyze_file",
                FileAnalysisInput(
                    run_id=run_id,
                    metadata=metadata,
                    parsed_url=parsed_url,
                    parsed_file=parsed_file,
                ),
            )
            for parsed_file in state["parsed_files"]
        ]

    async def _maybe_fetch_context(
        metadata: PRMetadata,
        parsed_url: Any,
        parsed_file: ParsedFile,
    ) -> str | None:
        nonlocal context_fetches_used
        if metadata.is_sample or parsed_url is None:
            return None
        if parsed_file.risk_score < deps.high_risk_context_threshold:
            return None
        remaining = deps.github_client.last_rate_limit_remaining
        if remaining is not None and remaining < deps.min_rate_limit_for_context:
            return None

        async with context_budget_lock:
            if context_fetches_used >= deps.max_context_fetches:
                return None
            context_fetches_used += 1

        try:
            content = await deps.github_client.fetch_file_content(
                parsed_url,
                parsed_file.path,
                metadata.head_sha,
            )
        except PRLensError:
            logger.warning("context.fetch.failed", file_path=parsed_file.path)
            return None

        if not content:
            return None
        return _extract_context_window(content, parsed_file)

    async def analyze_file(payload: FileAnalysisInput) -> dict[str, Any]:
        run_id = payload["run_id"]
        metadata = payload["metadata"]
        parsed_url = payload["parsed_url"]
        parsed_file = payload["parsed_file"]

        async with semaphore:
            started = time.perf_counter()
            _emit(
                FileStatusEvent(
                    event_id=_next_event_id(),
                    run_id=run_id,
                    payload=FileStatusPayload(file_path=parsed_file.path, status="analyzing"),
                )
            )

            surrounding_context = await _maybe_fetch_context(metadata, parsed_url, parsed_file)

            last_error: PRLensError | None = None
            review_output = None
            token_usage = TokenUsage()

            for attempt in range(2):
                try:
                    review_output, token_usage = await asyncio.wait_for(
                        deps.llm.review_file(
                            metadata,
                            parsed_file,
                            surrounding_context=surrounding_context,
                        ),
                        timeout=deps.per_file_timeout_seconds,
                    )
                    last_error = None
                    break
                except TimeoutError:
                    last_error = PRLensError(ErrorCode.LLM_TIMEOUT)
                except Exception as exc:
                    last_error = classify_llm_error(exc)

                if attempt == 0 and last_error.code in {
                    ErrorCode.LLM_TIMEOUT,
                    ErrorCode.LLM_OUTPUT_INVALID,
                }:
                    logger.warning(
                        "file.analysis.retrying",
                        file_path=parsed_file.path,
                        error_code=last_error.code.value,
                    )
                    continue
                break

            duration_ms = int((time.perf_counter() - started) * 1000)

            if last_error is not None or review_output is None:
                err = last_error or PRLensError(ErrorCode.INTERNAL_ERROR)
                logger.warning(
                    "file.analysis.failed",
                    file_path=parsed_file.path,
                    error_code=err.code.value,
                    duration_ms=duration_ms,
                )
                _emit(
                    FileStatusEvent(
                        event_id=_next_event_id(),
                        run_id=run_id,
                        payload=FileStatusPayload(
                            file_path=parsed_file.path,
                            status="failed",
                            findings_count=0,
                            duration_ms=duration_ms,
                            error_code=err.code,
                            error_message=err.message,
                        ),
                    )
                )
                return {
                    "file_findings": [],
                    "finding_adjustments": [],
                    "token_usages": [token_usage],
                    "partial_failures": [
                        FileFailure(
                            file_path=parsed_file.path,
                            error_code=err.code.value,
                            error_message=err.message,
                        )
                    ],
                    "files_reviewed_count": 0,
                }

            verified, adjustments = verify_file_findings(review_output.findings, parsed_file)

            for adj in adjustments:
                _emit(
                    FindingAdjustedEvent(
                        event_id=_next_event_id(),
                        run_id=run_id,
                        payload=adj,
                    )
                )
            for finding in verified:
                _emit(
                    FindingCreatedEvent(
                        event_id=_next_event_id(),
                        run_id=run_id,
                        payload=finding,
                    )
                )

            _emit(
                FileStatusEvent(
                    event_id=_next_event_id(),
                    run_id=run_id,
                    payload=FileStatusPayload(
                        file_path=parsed_file.path,
                        status="done",
                        findings_count=len(verified),
                        duration_ms=duration_ms,
                    ),
                )
            )
            return {
                "file_findings": verified,
                "finding_adjustments": adjustments,
                "token_usages": [token_usage],
                "partial_failures": [],
                "files_reviewed_count": 1,
            }

    async def verify_and_deduplicate(state: ReviewState) -> dict[str, Any]:
        run_id = state["run_id"]
        _emit_stage(run_id, "verifying", "Verifying line anchors and deduplicating findings", 80)
        deduped, dedup_adjustments = deduplicate_and_sort_findings(
            list(state.get("file_findings", []))
        )
        for adj in dedup_adjustments:
            _emit(
                FindingAdjustedEvent(
                    event_id=_next_event_id(),
                    run_id=run_id,
                    payload=adj,
                )
            )
        return {
            "verified_findings": deduped,
            "finding_adjustments": dedup_adjustments,
        }

    async def synthesize_summary(state: ReviewState) -> dict[str, Any]:
        run_id = state["run_id"]
        metadata = state["metadata"]
        findings = state.get("verified_findings", [])
        skipped_files = state.get("skipped_files", [])
        partial_failures = state.get("partial_failures", [])
        truncated = state.get("truncated", False)
        truncation_reason = state.get("truncation_reason")

        _emit_stage(run_id, "summarizing", "Synthesizing executive review summary", 92)

        sev_counter: Counter[Severity] = Counter(f.severity for f in findings)
        cat_counter: Counter[Category] = Counter(f.category for f in findings)
        severity_counts: dict[Severity, int] = dict(sev_counter)
        category_counts: dict[Category, int] = dict(cat_counter)

        summary_token_usage = TokenUsage()
        try:
            raw_summary, summary_token_usage = await asyncio.wait_for(
                deps.llm.summarize_pr(
                    metadata,
                    findings,
                    skipped_files,
                    partial_failures=[
                        f"{pf.file_path}: {pf.error_message}" for pf in partial_failures
                    ],
                    truncated=truncated,
                    truncation_reason=truncation_reason,
                ),
                timeout=deps.per_file_timeout_seconds,
            )
        except Exception as exc:
            logger.warning("summary.llm.fallback", error_type=type(exc).__name__)
            raw_summary = _fallback_summary(severity_counts, partial_failures, truncated)

        summary = PRSummary(
            verdict=raw_summary.verdict,
            risk_score=raw_summary.risk_score,
            executive_summary=raw_summary.executive_summary,
            top_blockers=raw_summary.top_blockers,
            recommended_next_steps=raw_summary.recommended_next_steps,
            severity_counts=severity_counts,
            category_counts=category_counts,
        )

        all_usages = [*state.get("token_usages", []), summary_token_usage]
        total_usage = sum_token_usage(all_usages)

        _emit(SummaryCreatedEvent(event_id=_next_event_id(), run_id=run_id, payload=summary))

        result = ReviewResult(
            run_id=run_id,
            metadata=metadata,
            files=[pf.path for pf in state.get("parsed_files", [])],
            findings=findings,
            summary=summary,
            token_usage=total_usage,
            prompt_version=deps.settings.prompt_version,
        )
        return {
            "summary": summary,
            "total_token_usage": total_usage,
            "result": result,
            "token_usages": [summary_token_usage],
        }

    return {
        "parse_and_validate": parse_and_validate,
        "route_source": route_source,
        "fetch_pr_data": fetch_pr_data,
        "load_sample_fixture": load_sample_fixture,
        "triage_and_plan": triage_and_plan,
        "route_after_triage": route_after_triage,
        "analyze_file": analyze_file,
        "verify_and_deduplicate": verify_and_deduplicate,
        "synthesize_summary": synthesize_summary,
    }
