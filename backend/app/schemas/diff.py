"""Structured unified diff representation with exact old/new line numbers."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DiffLineKind = Literal["context", "addition", "deletion"]
FileChangeStatus = Literal["added", "modified", "removed", "renamed", "copied", "changed"]


class DiffLine(BaseModel):
    """Single line inside a parsed unified diff hunk."""

    model_config = ConfigDict(frozen=True)

    kind: DiffLineKind
    content: str
    old_line: int | None = None
    new_line: int | None = None
    no_newline_at_eof: bool = False


class DiffHunk(BaseModel):
    """Single hunk block starting with an `@@ -old,+new @@` header."""

    model_config = ConfigDict(frozen=True)

    header: str
    old_start: int = Field(ge=0)
    old_count: int = Field(ge=0)
    new_start: int = Field(ge=0)
    new_count: int = Field(ge=0)
    lines: list[DiffLine]


class ParsedFile(BaseModel):
    """A changed file eligible for review with parsed diff hunks."""

    model_config = ConfigDict(frozen=True)

    path: str
    previous_path: str | None = None
    status: FileChangeStatus
    language: str | None = None
    additions: int = Field(ge=0)
    deletions: int = Field(ge=0)
    risk_score: int = Field(default=0, ge=0, le=100)
    hunks: list[DiffHunk] = Field(default_factory=list)


class SkippedFile(BaseModel):
    """A changed file skipped during triage with transparent rationale."""

    model_config = ConfigDict(frozen=True)

    path: str
    status: FileChangeStatus
    reason: str
    additions: int = Field(default=0, ge=0)
    deletions: int = Field(default=0, ge=0)
