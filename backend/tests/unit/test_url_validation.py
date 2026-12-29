"""Unit tests for strict GitHub PR URL validation and ReviewRequest DTO."""

from __future__ import annotations

import pytest
from app.observability.errors import ErrorCode, PRLensError
from app.schemas.request import ReviewRequest, parse_github_pr_url
from pydantic import ValidationError


@pytest.mark.parametrize(
    ("raw_url", "owner", "repo", "number"),
    [
        ("https://github.com/fastapi/fastapi/pull/1234", "fastapi", "fastapi", 1234),
        ("https://github.com/openai/openai-python/pull/42/", "openai", "openai-python", 42),
        ("  https://github.com/org-1/my.repo_2/pull/1  ", "org-1", "my.repo_2", 1),
    ],
)
def test_parse_valid_github_pr_urls(raw_url: str, owner: str, repo: str, number: int) -> None:
    parsed = parse_github_pr_url(raw_url)
    assert parsed.owner == owner
    assert parsed.repo == repo
    assert parsed.pull_number == number
    assert parsed.pr_ref == f"{owner}/{repo}#{number}"
    assert parsed.canonical_url == f"https://github.com/{owner}/{repo}/pull/{number}"


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "http://github.com/owner/repo/pull/1",
        "https://evil.com/owner/repo/pull/1",
        "https://api.github.com/repos/owner/repo/pulls/1",
        "https://user:pass@github.com/owner/repo/pull/1",
        "https://github.com:443/owner/repo/pull/1",
        "https://github.com/owner/repo/pull/1?tab=files",
        "https://github.com/owner/repo/pull/1#discussion_r123",
        "https://github.com/owner/repo/issues/1",
        "https://github.com/owner/repo/pull/0",
        "https://github.com/owner/repo/pull/abc",
        "https://github.com/owner/repo/pull/1/files",
        "https://github.com/owner/../pull/1",
        "https://github.com/-badowner/repo/pull/1",
        "https://github.com/owner/repo/pull/1\\extra",
        "https://127.0.0.1/owner/repo/pull/1",
    ],
)
def test_reject_invalid_or_unsafe_pr_urls(bad_url: str) -> None:
    with pytest.raises(PRLensError) as exc_info:
        parse_github_pr_url(bad_url)
    assert exc_info.value.code == ErrorCode.INVALID_PR_URL


def test_review_request_accepts_url_or_sample_only() -> None:
    req_url = ReviewRequest(pr_url="https://github.com/pallets/flask/pull/5000/")
    assert req_url.pr_url == "https://github.com/pallets/flask/pull/5000"
    assert req_url.sample_id is None

    req_sample = ReviewRequest(sample_id="auth-sql-injection")
    assert req_sample.sample_id == "auth-sql-injection"
    assert req_sample.pr_url is None

    with pytest.raises(ValidationError):
        ReviewRequest()

    with pytest.raises(ValidationError):
        ReviewRequest(
            pr_url="https://github.com/pallets/flask/pull/5000",
            sample_id="auth-sql-injection",
        )

    with pytest.raises(ValidationError):
        ReviewRequest(sample_id="auth-sql-injection", extra_field="nope")  # type: ignore[call-arg]
