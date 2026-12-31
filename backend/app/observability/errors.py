"""Typed error taxonomy and transport mapping for PR-Lens."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class ErrorCode(StrEnum):
    """Canonical error codes shared across HTTP responses and SSE `run.error` events."""

    INVALID_PR_URL = "INVALID_PR_URL"
    INVALID_REQUEST = "INVALID_REQUEST"
    APP_RATE_LIMITED = "APP_RATE_LIMITED"
    PR_NOT_FOUND = "PR_NOT_FOUND"
    PR_ACCESS_DENIED = "PR_ACCESS_DENIED"
    GITHUB_RATE_LIMITED = "GITHUB_RATE_LIMITED"
    GITHUB_UPSTREAM_ERROR = "GITHUB_UPSTREAM_ERROR"
    PR_EMPTY_DIFF = "PR_EMPTY_DIFF"
    PR_TOO_LARGE = "PR_TOO_LARGE"
    PARTIAL_FILE_FAILURE = "PARTIAL_FILE_FAILURE"
    LLM_QUOTA_EXCEEDED = "LLM_QUOTA_EXCEEDED"
    LLM_TIMEOUT = "LLM_TIMEOUT"
    REVIEW_TIMEOUT = "REVIEW_TIMEOUT"
    LLM_OUTPUT_INVALID = "LLM_OUTPUT_INVALID"
    CLIENT_DISCONNECTED = "CLIENT_DISCONNECTED"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    AUTH_INVALID_STATE = "AUTH_INVALID_STATE"
    AUTH_NOT_CONFIGURED = "AUTH_NOT_CONFIGURED"
    CSRF_INVALID = "CSRF_INVALID"
    GITHUB_AUTH_FAILED = "GITHUB_AUTH_FAILED"
    GITHUB_PUBLISH_FAILED = "GITHUB_PUBLISH_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


@dataclass(frozen=True, slots=True)
class ErrorPolicy:
    """Default delivery metadata for an error code."""

    http_status: int
    retryable: bool
    default_message: str


ERROR_POLICIES: dict[ErrorCode, ErrorPolicy] = {
    ErrorCode.INVALID_PR_URL: ErrorPolicy(
        http_status=422,
        retryable=False,
        default_message="Expected a public GitHub PR URL like https://github.com/owner/repo/pull/123.",
    ),
    ErrorCode.INVALID_REQUEST: ErrorPolicy(
        http_status=422,
        retryable=False,
        default_message="Invalid review request payload.",
    ),
    ErrorCode.APP_RATE_LIMITED: ErrorPolicy(
        http_status=429,
        retryable=True,
        default_message="Rate limit exceeded. Please wait before starting another review.",
    ),
    ErrorCode.PR_NOT_FOUND: ErrorPolicy(
        http_status=404,
        retryable=False,
        default_message="Pull request was not found. It may be private, deleted, or mistyped.",
    ),
    ErrorCode.PR_ACCESS_DENIED: ErrorPolicy(
        http_status=403,
        retryable=False,
        default_message="Access to this repository or pull request was denied.",
    ),
    ErrorCode.GITHUB_RATE_LIMITED: ErrorPolicy(
        http_status=429,
        retryable=True,
        default_message="GitHub API rate limit reached. Try again after reset or pick a sample PR.",
    ),
    ErrorCode.GITHUB_UPSTREAM_ERROR: ErrorPolicy(
        http_status=502,
        retryable=True,
        default_message="Unable to fetch pull request data from GitHub right now.",
    ),
    ErrorCode.PR_EMPTY_DIFF: ErrorPolicy(
        http_status=422,
        retryable=False,
        default_message="This pull request has no reviewable text diff.",
    ),
    ErrorCode.PR_TOO_LARGE: ErrorPolicy(
        http_status=413,
        retryable=False,
        default_message="This pull request exceeds the sandbox size limits.",
    ),
    ErrorCode.PARTIAL_FILE_FAILURE: ErrorPolicy(
        http_status=200,
        retryable=True,
        default_message="One or more files could not be analyzed completely.",
    ),
    ErrorCode.LLM_QUOTA_EXCEEDED: ErrorPolicy(
        http_status=429,
        retryable=True,
        default_message="AI review capacity is temporarily exhausted. Please try again shortly.",
    ),
    ErrorCode.LLM_TIMEOUT: ErrorPolicy(
        http_status=504,
        retryable=True,
        default_message="AI analysis timed out while reviewing a file.",
    ),
    ErrorCode.REVIEW_TIMEOUT: ErrorPolicy(
        http_status=504,
        retryable=True,
        default_message="The review exceeded the maximum allowed execution time.",
    ),
    ErrorCode.LLM_OUTPUT_INVALID: ErrorPolicy(
        http_status=502,
        retryable=True,
        default_message="AI output could not be validated against the review schema.",
    ),
    ErrorCode.CLIENT_DISCONNECTED: ErrorPolicy(
        http_status=499,
        retryable=False,
        default_message="Review cancelled because the client disconnected.",
    ),
    ErrorCode.AUTH_REQUIRED: ErrorPolicy(
        http_status=401,
        retryable=False,
        default_message="Sign in with GitHub to access this resource.",
    ),
    ErrorCode.AUTH_INVALID_STATE: ErrorPolicy(
        http_status=400,
        retryable=False,
        default_message=(
            "GitHub sign-in state is missing, expired, or already used. Please try again."
        ),
    ),
    ErrorCode.AUTH_NOT_CONFIGURED: ErrorPolicy(
        http_status=503,
        retryable=False,
        default_message="GitHub App authentication is not configured on this server.",
    ),
    ErrorCode.CSRF_INVALID: ErrorPolicy(
        http_status=403,
        retryable=False,
        default_message="Invalid or missing CSRF verification token.",
    ),
    ErrorCode.GITHUB_AUTH_FAILED: ErrorPolicy(
        http_status=401,
        retryable=True,
        default_message=(
            "GitHub authentication failed or your session expired. Please sign in again."
        ),
    ),
    ErrorCode.GITHUB_PUBLISH_FAILED: ErrorPolicy(
        http_status=422,
        retryable=False,
        default_message="GitHub could not publish this pull request review.",
    ),
    ErrorCode.INTERNAL_ERROR: ErrorPolicy(
        http_status=500,
        retryable=False,
        default_message="An unexpected error occurred. Please retry with the run reference ID.",
    ),
}


class ErrorDetail(BaseModel):
    """Serializable error payload for HTTP JSON and SSE error responses."""

    model_config = ConfigDict(frozen=True)

    code: ErrorCode
    message: str
    retryable: bool
    retry_after_seconds: int | None = None
    request_id: str | None = None


class PRLensError(Exception):
    """Base domain exception carrying a canonical ErrorCode and safe user message."""

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        *,
        retry_after_seconds: int | None = None,
        retryable: bool | None = None,
        http_status: int | None = None,
    ) -> None:
        policy = ERROR_POLICIES[code]
        self.code = code
        self.message = message or policy.default_message
        self.retryable = policy.retryable if retryable is None else retryable
        self.http_status = policy.http_status if http_status is None else http_status
        self.retry_after_seconds = retry_after_seconds
        super().__init__(self.message)

    def to_detail(self, request_id: str | None = None) -> ErrorDetail:
        """Convert this exception into a safe, client-facing ErrorDetail."""
        return ErrorDetail(
            code=self.code,
            message=self.message,
            retryable=self.retryable,
            retry_after_seconds=self.retry_after_seconds,
            request_id=request_id,
        )
