"""Request DTOs and strict GitHub Pull Request URL validation."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.observability.errors import ErrorCode, PRLensError

# GitHub usernames/orgs: 1-39 chars, alphanumeric or internal hyphens.
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
# GitHub repo names: 1-100 chars, alphanumeric plus ., _, - (reject "." and "..").
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_PULL_PATH_RE = re.compile(r"^/([^/]+)/([^/]+)/pull/([1-9][0-9]*)/?$")
_SAMPLE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")


class ParsedPrUrl(BaseModel):
    """Canonical representation of a validated public GitHub Pull Request URL."""

    model_config = ConfigDict(frozen=True)

    owner: str
    repo: str
    pull_number: int = Field(ge=1)

    @property
    def pr_ref(self) -> str:
        return f"{self.owner}/{self.repo}#{self.pull_number}"

    @property
    def canonical_url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}/pull/{self.pull_number}"


def parse_github_pr_url(raw_url: str) -> ParsedPrUrl:
    """Validate and parse a public GitHub Pull Request URL strictly to prevent SSRF.

    Accepts only `https://github.com/{owner}/{repo}/pull/{number}` (optional trailing slash),
    rejecting credentials, custom ports, non-HTTPS schemes, query strings, fragments,
    alternate hosts, and invalid owner/repo/number segments.
    """
    cleaned = raw_url.strip()
    if not cleaned:
        raise PRLensError(ErrorCode.INVALID_PR_URL, "Pull request URL cannot be empty.")

    if any(ch.isspace() for ch in cleaned) or "\\" in cleaned:
        raise PRLensError(ErrorCode.INVALID_PR_URL, "Pull request URL contains invalid characters.")

    parsed = urlsplit(cleaned)
    if parsed.scheme != "https":
        raise PRLensError(
            ErrorCode.INVALID_PR_URL,
            "Pull request URL must use https://github.com/.",
        )

    if parsed.username is not None or parsed.password is not None:
        raise PRLensError(
            ErrorCode.INVALID_PR_URL,
            "Pull request URL must not include embedded credentials.",
        )

    if parsed.port is not None:
        raise PRLensError(
            ErrorCode.INVALID_PR_URL,
            "Pull request URL must not specify a custom port.",
        )

    if (parsed.hostname or "").lower() != "github.com":
        raise PRLensError(
            ErrorCode.INVALID_PR_URL,
            "Only public github.com pull request URLs are supported.",
        )

    if parsed.query or parsed.fragment:
        raise PRLensError(
            ErrorCode.INVALID_PR_URL,
            "Please paste the base PR URL without query parameters or fragments.",
        )

    match = _PULL_PATH_RE.match(parsed.path)
    if not match:
        raise PRLensError(
            ErrorCode.INVALID_PR_URL,
            "Expected format: https://github.com/owner/repo/pull/123",
        )

    owner, repo, number_str = match.groups()
    if not _OWNER_RE.match(owner):
        raise PRLensError(ErrorCode.INVALID_PR_URL, "Invalid GitHub owner or organization name.")

    if repo in {".", ".."} or not _REPO_RE.match(repo):
        raise PRLensError(ErrorCode.INVALID_PR_URL, "Invalid GitHub repository name.")

    return ParsedPrUrl(owner=owner, repo=repo, pull_number=int(number_str))


class ReviewRequest(BaseModel):
    """Incoming payload for starting a streaming PR review."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    pr_url: str | None = Field(default=None, max_length=300)
    sample_id: str | None = Field(default=None, max_length=64)
    skip_cache: bool = False

    @field_validator("pr_url")
    @classmethod
    def _validate_pr_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return parse_github_pr_url(value).canonical_url

    @field_validator("sample_id")
    @classmethod
    def _validate_sample_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _SAMPLE_ID_RE.match(value):
            raise ValueError("Invalid sample_id format.")
        return value

    @model_validator(mode="after")
    def _require_exactly_one_source(self) -> ReviewRequest:
        has_url = self.pr_url is not None
        has_sample = self.sample_id is not None
        if has_url == has_sample:
            raise ValueError("Provide exactly one of 'pr_url' or 'sample_id'.")
        return self
