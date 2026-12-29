"""Review finding, structured LLM output, PR metadata, and summary schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["critical", "high", "medium", "low", "nit"]
Category = Literal[
    "security",
    "bug",
    "performance",
    "logic",
    "edge-case",
    "maintainability",
]
ReviewSide = Literal["RIGHT", "LEFT"]
ReviewVerdict = Literal["APPROVE", "COMMENT", "REQUEST_CHANGES"]
FileAnalysisStatus = Literal["queued", "analyzing", "done", "skipped", "failed"]


class PRMetadata(BaseModel):
    """Normalized metadata for either a live GitHub PR or a bundled sample PR."""

    model_config = ConfigDict(frozen=True)

    pr_ref: str
    url: str | None = None
    title: str
    description: str = ""
    author: str
    repo: str
    number: int = Field(ge=1)
    base_ref: str
    head_ref: str
    head_sha: str
    additions: int = Field(ge=0)
    deletions: int = Field(ge=0)
    changed_files: int = Field(ge=0)
    is_sample: bool = False
    sample_id: str | None = None


class FindingDraft(BaseModel):
    """LLM-generated finding before deterministic line-anchor verification."""

    file_path: str
    hunk_header: str = ""
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    side: ReviewSide = "RIGHT"
    severity: Severity
    category: Category
    title: str = Field(min_length=3, max_length=140)
    explanation: str = Field(min_length=10, max_length=2000)
    evidence_snippet: str = ""
    suggested_patch: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)


class FileReviewOutput(BaseModel):
    """Structured output schema returned by Gemini per file."""

    file_path: str
    findings: list[FindingDraft] = Field(default_factory=list)
    file_notes: str | None = None


class Finding(BaseModel):
    """Verified review finding anchored to a real diff line (or file-level fallback)."""

    model_config = ConfigDict(frozen=True)

    id: str
    file_path: str
    hunk_header: str = ""
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)
    side: ReviewSide = "RIGHT"
    severity: Severity
    category: Category
    title: str
    explanation: str
    evidence_snippet: str = ""
    suggested_patch: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    is_file_level: bool = False


class PRSummaryOutput(BaseModel):
    """Structured executive synthesis returned by Gemini."""

    verdict: ReviewVerdict
    risk_score: int = Field(ge=0, le=100)
    executive_summary: str = Field(min_length=10, max_length=2000)
    top_blockers: list[str] = Field(default_factory=list, max_length=5)
    recommended_next_steps: list[str] = Field(default_factory=list, max_length=5)


class PRSummary(PRSummaryOutput):
    """Final PR summary augmented with deterministic severity and category counts."""

    model_config = ConfigDict(frozen=True)

    severity_counts: dict[Severity, int] = Field(default_factory=dict)
    category_counts: dict[Category, int] = Field(default_factory=dict)


class TokenUsage(BaseModel):
    """Aggregated token consumption across all LLM calls in a review run."""

    model_config = ConfigDict(frozen=True)

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)


class ReviewResult(BaseModel):
    """Complete review result suitable for caching and client-side export."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    metadata: PRMetadata
    files: list[str] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    summary: PRSummary
    token_usage: TokenUsage = Field(default_factory=TokenUsage)
    prompt_version: str = "v1"
