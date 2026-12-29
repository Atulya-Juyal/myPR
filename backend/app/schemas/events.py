"""Discriminated union of Server-Sent Event (SSE) payloads."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.observability.errors import ErrorCode
from app.schemas.diff import ParsedFile, SkippedFile
from app.schemas.review import (
    FileAnalysisStatus,
    Finding,
    PRMetadata,
    PRSummary,
    TokenUsage,
)

PipelineStage = Literal[
    "validating",
    "fetching",
    "triaging",
    "analyzing",
    "verifying",
    "summarizing",
    "completed",
]


class _BaseEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    event_id: str
    run_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RunStartedPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    pr_ref: str
    is_sample: bool
    cache_hit: bool = False
    prompt_version: str
    trace_url: str | None = None


class StageChangedPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    stage: PipelineStage
    label: str
    progress_pct: int = Field(ge=0, le=100)


class DiffParsedPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    files: list[ParsedFile]
    skipped_files: list[SkippedFile] = Field(default_factory=list)
    truncated: bool = False
    truncation_reason: str | None = None


class FileStatusPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    file_path: str
    status: FileAnalysisStatus
    findings_count: int = Field(default=0, ge=0)
    duration_ms: int | None = Field(default=None, ge=0)
    error_code: ErrorCode | None = None
    error_message: str | None = None


class FindingAdjustedPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    file_path: str
    action: Literal["clamped_to_file", "dropped", "deduplicated"]
    reason: str


class RunCompletedPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    duration_ms: int = Field(ge=0)
    files_reviewed: int = Field(ge=0)
    files_skipped: int = Field(ge=0)
    findings_count: int = Field(ge=0)
    dropped_invalid_anchors: int = Field(ge=0)
    partial_failures: int = Field(ge=0)
    token_usage: TokenUsage = Field(default_factory=TokenUsage)
    cache_hit: bool = False


class RunErrorPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: ErrorCode
    message: str
    retryable: bool
    retry_after_seconds: int | None = None


class PingPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: int = Field(ge=0)


class RunStartedEvent(_BaseEvent):
    type: Literal["run.started"] = "run.started"
    payload: RunStartedPayload


class StageChangedEvent(_BaseEvent):
    type: Literal["stage.changed"] = "stage.changed"
    payload: StageChangedPayload


class PrMetadataEvent(_BaseEvent):
    type: Literal["pr.metadata"] = "pr.metadata"
    payload: PRMetadata


class DiffParsedEvent(_BaseEvent):
    type: Literal["diff.parsed"] = "diff.parsed"
    payload: DiffParsedPayload


class FileStatusEvent(_BaseEvent):
    type: Literal["file.status"] = "file.status"
    payload: FileStatusPayload


class FindingCreatedEvent(_BaseEvent):
    type: Literal["finding.created"] = "finding.created"
    payload: Finding


class FindingAdjustedEvent(_BaseEvent):
    type: Literal["finding.adjusted"] = "finding.adjusted"
    payload: FindingAdjustedPayload


class SummaryCreatedEvent(_BaseEvent):
    type: Literal["summary.created"] = "summary.created"
    payload: PRSummary


class RunCompletedEvent(_BaseEvent):
    type: Literal["run.completed"] = "run.completed"
    payload: RunCompletedPayload


class RunErrorEvent(_BaseEvent):
    type: Literal["run.error"] = "run.error"
    payload: RunErrorPayload


class PingEvent(_BaseEvent):
    type: Literal["ping"] = "ping"
    payload: PingPayload


SSEEvent = Annotated[
    RunStartedEvent
    | StageChangedEvent
    | PrMetadataEvent
    | DiffParsedEvent
    | FileStatusEvent
    | FindingCreatedEvent
    | FindingAdjustedEvent
    | SummaryCreatedEvent
    | RunCompletedEvent
    | RunErrorEvent
    | PingEvent,
    Field(discriminator="type"),
]
