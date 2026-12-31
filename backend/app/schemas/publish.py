"""Pydantic schemas for publishing myPR reviews back to GitHub pull requests."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.review import Category, ReviewSide, ReviewVerdict, Severity


class PublishFindingInput(BaseModel):
    """Single verified finding selected by the user to publish on GitHub."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1, max_length=128)
    file_path: str = Field(min_length=1, max_length=1024)
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)
    side: ReviewSide = "RIGHT"
    severity: Severity
    category: Category
    title: str = Field(min_length=1, max_length=200)
    explanation: str = Field(min_length=1, max_length=4000)
    suggested_patch: str | None = Field(default=None, max_length=12000)
    is_file_level: bool = False


class PublishReviewRequest(BaseModel):
    """Payload for `POST /api/github/reviews/publish`."""

    model_config = ConfigDict(frozen=True)

    repo: str = Field(min_length=3, max_length=201)
    pull_number: int = Field(ge=1)
    commit_id: str | None = Field(default=None, max_length=64)
    event: ReviewVerdict = "COMMENT"
    summary: str = Field(min_length=1, max_length=8000)
    risk_score: int | None = Field(default=None, ge=0, le=100)
    findings: list[PublishFindingInput] = Field(default_factory=list, max_length=50)


class PublishReviewResponse(BaseModel):
    """Result returned after posting a batched review onto a GitHub pull request."""

    model_config = ConfigDict(frozen=True)

    review_id: int
    html_url: str
    repo: str
    pull_number: int
    event_posted: ReviewVerdict
    verdict_downgraded: bool = False
    inline_comments_posted: int = 0
    fallback_comments_count: int = 0
    commit_id: str
    message: str
