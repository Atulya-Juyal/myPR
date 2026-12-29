"""Schemas for curated sample Pull Requests exposed via GET /api/samples."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.review import PRMetadata


class SampleEvalHint(BaseModel):
    """Internal seeded-bug hint used by offline/LangSmith evaluation harnesses."""

    model_config = ConfigDict(frozen=True)

    id: str
    file_path: str
    category: str
    severity_at_least: str
    description: str


class SampleSummary(BaseModel):
    """Public metadata shown in the Sample PR picker on the landing page."""

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    subtitle: str
    repo: str
    number: int = Field(ge=1)
    languages: list[str]
    tags: list[str]
    changed_files: int = Field(ge=0)
    additions: int = Field(ge=0)
    deletions: int = Field(ge=0)
    estimated_seconds: int = Field(ge=1)


class SampleListResponse(BaseModel):
    """Response envelope for GET /api/samples."""

    model_config = ConfigDict(frozen=True)

    samples: list[SampleSummary]


class RawChangedFile(BaseModel):
    """Normalized changed file record produced by GitHub API or sample fixtures."""

    model_config = ConfigDict(frozen=True)

    path: str
    previous_path: str | None = None
    status: str
    additions: int = Field(default=0, ge=0)
    deletions: int = Field(default=0, ge=0)
    patch: str | None = None


class LoadedSample(BaseModel):
    """Full bundled sample PR including unified diffs and internal eval hints."""

    model_config = ConfigDict(frozen=True)

    summary: SampleSummary
    metadata: PRMetadata
    files: list[RawChangedFile]
    eval_hints: list[SampleEvalHint] = Field(default_factory=list)
