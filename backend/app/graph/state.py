"""LangGraph state definitions and dependency container for PR-Lens reviews."""

from __future__ import annotations

import operator
from dataclasses import dataclass, field
from typing import Annotated, TypedDict

from app.config import Settings
from app.schemas.diff import ParsedFile, SkippedFile
from app.schemas.events import FindingAdjustedPayload
from app.schemas.request import ParsedPrUrl
from app.schemas.review import Finding, PRMetadata, PRSummary, ReviewResult, TokenUsage
from app.schemas.samples import RawChangedFile
from app.services.github_client import GitHubClient
from app.services.llm import ReviewerLLM


@dataclass(frozen=True, slots=True)
class FileFailure:
    """Isolated per-file review failure recorded without aborting the PR review."""

    file_path: str
    error_code: str
    error_message: str


@dataclass(frozen=True, slots=True)
class ReviewGraphDeps:
    """Runtime dependencies injected into the compiled LangGraph workflow."""

    settings: Settings
    github_client: GitHubClient
    llm: ReviewerLLM
    max_context_fetches: int = 4
    per_file_timeout_seconds: float = 45.0
    high_risk_context_threshold: int = 65
    min_rate_limit_for_context: int = 15
    _extra: dict[str, object] = field(default_factory=dict)


class FileAnalysisInput(TypedDict):
    """Payload passed to each parallel `analyze_file` branch via LangGraph Send."""

    run_id: str
    metadata: PRMetadata
    parsed_url: ParsedPrUrl | None
    parsed_file: ParsedFile


class ReviewState(TypedDict, total=False):
    """Shared graph state with additive reducers for parallel fan-out outputs."""

    run_id: str
    pr_url: str | None
    sample_id: str | None
    parsed_url: ParsedPrUrl | None
    metadata: PRMetadata
    raw_files: list[RawChangedFile]
    parsed_files: list[ParsedFile]
    skipped_files: list[SkippedFile]
    truncated: bool
    truncation_reason: str | None
    total_patch_bytes: int

    # Aggregated across parallel `analyze_file` Send branches
    file_findings: Annotated[list[Finding], operator.add]
    finding_adjustments: Annotated[list[FindingAdjustedPayload], operator.add]
    token_usages: Annotated[list[TokenUsage], operator.add]
    partial_failures: Annotated[list[FileFailure], operator.add]
    files_reviewed_count: Annotated[int, operator.add]

    # Final verified & synthesized outputs
    verified_findings: list[Finding]
    summary: PRSummary
    total_token_usage: TokenUsage
    result: ReviewResult
