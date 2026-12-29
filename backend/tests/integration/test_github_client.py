"""Integration tests for GitHubClient using httpx.MockTransport."""

from __future__ import annotations

import base64
import time

import httpx
import pytest
from app.observability.errors import ErrorCode, PRLensError
from app.schemas.request import parse_github_pr_url
from app.services.github_client import GitHubClient

_PR_URL = parse_github_pr_url("https://github.com/acme/demo/pull/42")


def _pr_payload() -> dict[str, object]:
    return {
        "title": "Fix race condition",
        "body": "Adds locking around shared map.",
        "user": {"login": "octocat"},
        "base": {"ref": "main"},
        "head": {"ref": "fix/race", "sha": "abc123def"},
        "additions": 10,
        "deletions": 2,
        "changed_files": 2,
    }


async def test_fetch_pr_with_pagination_and_auth_header() -> None:
    seen_auth: list[str | None] = []
    seen_pages: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_auth.append(request.headers.get("authorization"))
        if request.url.path == "/repos/acme/demo/pulls/42":
            return httpx.Response(
                200,
                json=_pr_payload(),
                headers={"x-ratelimit-remaining": "4999"},
            )
        if request.url.path == "/repos/acme/demo/pulls/42/files":
            page = request.url.params.get("page", "1")
            seen_pages.append(page)
            if page == "1":
                batch = [
                    {
                        "filename": f"src/file_{i}.py",
                        "status": "added",
                        "additions": 1,
                        "deletions": 0,
                        "patch": "@@ -0,0 +1,1 @@\n+x = 1\n",
                    }
                    for i in range(100)
                ]
                return httpx.Response(200, json=batch)
            return httpx.Response(
                200,
                json=[
                    {
                        "filename": "src/last.py",
                        "status": "modified",
                        "additions": 1,
                        "deletions": 1,
                        "patch": "@@ -1 +1 @@\n-a\n+b\n",
                    }
                ],
            )
        return httpx.Response(404)

    client = GitHubClient(
        token="ghp_test_token_value",
        transport=httpx.MockTransport(handler),
        backoff_base_seconds=0.0,
    )
    metadata, files = await client.fetch_pr(_PR_URL)
    assert metadata.pr_ref == "acme/demo#42"
    assert metadata.author == "octocat"
    assert metadata.head_sha == "abc123def"
    assert len(files) == 101
    assert seen_pages == ["1", "2"]
    assert all(h == "Bearer ghp_test_token_value" for h in seen_auth)
    assert client.last_rate_limit_remaining == 4999


async def test_blocks_disallowed_redirect_and_strips_auth_on_allowed_cross_host() -> None:
    def evil_redirect(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://evil.internal/metadata"})

    evil_client = GitHubClient(
        token="ghp_secret",
        transport=httpx.MockTransport(evil_redirect),
    )
    with pytest.raises(PRLensError) as exc_info:
        await evil_client.fetch_pr_metadata(_PR_URL)
    assert exc_info.value.code == ErrorCode.GITHUB_UPSTREAM_ERROR

    auth_on_hops: list[tuple[str, str | None]] = []

    def raw_redirect(request: httpx.Request) -> httpx.Response:
        auth_on_hops.append((request.url.host, request.headers.get("authorization")))
        if request.url.host == "api.github.com":
            return httpx.Response(
                302,
                headers={"location": "https://raw.githubusercontent.com/acme/demo/abc/file.json"},
            )
        return httpx.Response(200, json=_pr_payload())

    cross_host_client = GitHubClient(
        token="ghp_secret",
        transport=httpx.MockTransport(raw_redirect),
    )
    meta = await cross_host_client.fetch_pr_metadata(_PR_URL)
    assert meta.number == 42
    assert auth_on_hops == [
        ("api.github.com", "Bearer ghp_secret"),
        ("raw.githubusercontent.com", None),
    ]


async def test_error_mapping_404_403_429_and_502_retry() -> None:
    not_found = GitHubClient(transport=httpx.MockTransport(lambda _r: httpx.Response(404)))
    with pytest.raises(PRLensError) as exc_404:
        await not_found.fetch_pr_metadata(_PR_URL)
    assert exc_404.value.code == ErrorCode.PR_NOT_FOUND

    future_reset = str(int(time.time()) + 120)
    rate_limited = GitHubClient(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(
                403,
                headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": future_reset},
                json={"message": "API rate limit exceeded"},
            )
        )
    )
    with pytest.raises(PRLensError) as exc_rl:
        await rate_limited.fetch_pr_metadata(_PR_URL)
    assert exc_rl.value.code == ErrorCode.GITHUB_RATE_LIMITED
    assert exc_rl.value.retry_after_seconds is not None
    assert exc_rl.value.retry_after_seconds >= 1

    denied = GitHubClient(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(403, json={"message": "Repository access blocked"})
        )
    )
    with pytest.raises(PRLensError) as exc_403:
        await denied.fetch_pr_metadata(_PR_URL)
    assert exc_403.value.code == ErrorCode.PR_ACCESS_DENIED

    too_many = GitHubClient(
        transport=httpx.MockTransport(lambda _r: httpx.Response(429, headers={"retry-after": "30"}))
    )
    with pytest.raises(PRLensError) as exc_429:
        await too_many.fetch_pr_metadata(_PR_URL)
    assert exc_429.value.code == ErrorCode.GITHUB_RATE_LIMITED
    assert exc_429.value.retry_after_seconds == 30

    attempts = {"count": 0}

    def flaky(_request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(502)
        return httpx.Response(200, json=_pr_payload())

    flaky_client = GitHubClient(
        transport=httpx.MockTransport(flaky),
        max_retries=2,
        backoff_base_seconds=0.0,
    )
    recovered = await flaky_client.fetch_pr_metadata(_PR_URL)
    assert recovered.title == "Fix race condition"
    assert attempts["count"] == 2


async def test_timeout_retries_then_raises_upstream_error() -> None:
    calls = {"count": 0}

    def always_timeout(_request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        raise httpx.ReadTimeout("timed out")

    client = GitHubClient(
        transport=httpx.MockTransport(always_timeout),
        max_retries=1,
        backoff_base_seconds=0.0,
    )
    with pytest.raises(PRLensError) as exc_info:
        await client.fetch_pr_metadata(_PR_URL)
    assert exc_info.value.code == ErrorCode.GITHUB_UPSTREAM_ERROR
    assert calls["count"] == 2


async def test_fetch_file_content_decodes_utf8_and_enforces_size_cap() -> None:
    source = "def ok():\n    return True\n"
    encoded = base64.b64encode(source.encode("utf-8")).decode("ascii")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/small.py"):
            return httpx.Response(
                200,
                json={"size": len(source), "encoding": "base64", "content": encoded},
            )
        if request.url.path.endswith("/huge.py"):
            return httpx.Response(
                200,
                json={"size": 500_000, "encoding": "base64", "content": encoded},
            )
        return httpx.Response(404)

    client = GitHubClient(transport=httpx.MockTransport(handler))
    assert await client.fetch_file_content(_PR_URL, "src/small.py", "abc123") == source
    assert await client.fetch_file_content(_PR_URL, "src/huge.py", "abc123", max_bytes=1024) is None
    assert await client.fetch_file_content(_PR_URL, "src/missing.py", "abc123") is None
