"""Async GitHub REST API client with retry, rate-limit inspection, and SSRF protections."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import random
import time
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

import httpx

from app.observability.errors import ErrorCode, PRLensError
from app.observability.logging import get_logger
from app.schemas.request import ParsedPrUrl
from app.schemas.review import PRMetadata
from app.schemas.samples import RawChangedFile

logger = get_logger(__name__)

_DEFAULT_ALLOWED_HOSTS: frozenset[str] = frozenset(
    {"api.github.com", "github.com", "raw.githubusercontent.com"}
)
_MAX_REDIRECTS = 3
_MAX_FETCH_PAGES = 3  # 300 files max per PR to stay gentle on GitHub rate limits
_PER_PAGE = 100
_MAX_CONTEXT_FILE_BYTES = 128_000


def _compute_retry_after_seconds(headers: httpx.Headers) -> int | None:
    retry_after = headers.get("retry-after")
    if retry_after:
        try:
            return max(1, int(float(retry_after)))
        except ValueError:
            pass

    reset_header = headers.get("x-ratelimit-reset")
    if reset_header:
        try:
            reset_ts = int(reset_header)
            delta = reset_ts - int(time.time())
            return max(1, delta)
        except ValueError:
            pass
    return None


def _is_github_rate_limit(response: httpx.Response) -> bool:
    if response.status_code == 429:
        return True
    if response.status_code != 403:
        return False
    if response.headers.get("x-ratelimit-remaining") == "0":
        return True
    body_lower = response.text.lower()
    return "rate limit" in body_lower or "secondary rate limit" in body_lower


class GitHubClient:
    """Bounded, read-only async client for public GitHub pull request data."""

    def __init__(
        self,
        *,
        token: str | None = None,
        base_url: str = "https://api.github.com",
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
        backoff_base_seconds: float = 0.35,
        transport: httpx.AsyncBaseTransport | None = None,
        allowed_hosts: frozenset[str] | None = None,
    ) -> None:
        self._token = token.strip() if token else None
        self._base_url = base_url.rstrip("/")
        self._base_host = (urlsplit(self._base_url).hostname or "").lower()
        self._timeout = httpx.Timeout(timeout_seconds, connect=min(5.0, timeout_seconds))
        self._max_retries = max_retries
        self._backoff_base_seconds = backoff_base_seconds
        self._transport = transport
        default_hosts = set(_DEFAULT_ALLOWED_HOSTS)
        if self._base_host:
            default_hosts.add(self._base_host)
        self._allowed_hosts: frozenset[str] = (
            allowed_hosts if allowed_hosts is not None else frozenset(default_hosts)
        )
        self.last_rate_limit_remaining: int | None = None

    def _build_headers(self, *, include_auth: bool) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "pr-lens-sandbox/0.1",
        }
        if include_auth and self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _validate_target_url(self, url: str) -> str:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or host not in self._allowed_hosts:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "Blocked redirect or request to a disallowed upstream host.",
                retryable=False,
            )
        return host

    async def _sleep_backoff(self, attempt: int) -> None:
        jitter = random.uniform(0.0, 0.2)
        await asyncio.sleep(self._backoff_base_seconds * (2**attempt) + jitter)

    async def _get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self._base_url}/{path.lstrip('/')}"
        async with httpx.AsyncClient(
            timeout=self._timeout,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            for attempt in range(self._max_retries + 1):
                current_url = url
                current_params = params
                try:
                    response = await self._request_with_safe_redirects(
                        client,
                        current_url,
                        params=current_params,
                    )
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    if attempt < self._max_retries:
                        logger.warning(
                            "github.request.retrying",
                            attempt=attempt + 1,
                            error_type=type(exc).__name__,
                        )
                        await self._sleep_backoff(attempt)
                        continue
                    raise PRLensError(
                        ErrorCode.GITHUB_UPSTREAM_ERROR,
                        "Timed out or lost connection while contacting GitHub.",
                    ) from exc

                remaining = response.headers.get("x-ratelimit-remaining")
                if remaining is not None:
                    with contextlib.suppress(ValueError):
                        self.last_rate_limit_remaining = int(remaining)

                if response.status_code == 200:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise PRLensError(
                            ErrorCode.GITHUB_UPSTREAM_ERROR,
                            "GitHub returned malformed JSON.",
                        ) from exc

                if response.status_code == 404:
                    raise PRLensError(ErrorCode.PR_NOT_FOUND)

                if _is_github_rate_limit(response):
                    retry_after = _compute_retry_after_seconds(response.headers)
                    raise PRLensError(
                        ErrorCode.GITHUB_RATE_LIMITED,
                        retry_after_seconds=retry_after,
                    )

                if response.status_code in {401, 403}:
                    raise PRLensError(ErrorCode.PR_ACCESS_DENIED)

                if response.status_code >= 500 and attempt < self._max_retries:
                    logger.warning(
                        "github.response.retrying",
                        status_code=response.status_code,
                        attempt=attempt + 1,
                    )
                    await self._sleep_backoff(attempt)
                    continue

                raise PRLensError(
                    ErrorCode.GITHUB_UPSTREAM_ERROR,
                    f"GitHub API returned unexpected status {response.status_code}.",
                )

        raise PRLensError(ErrorCode.GITHUB_UPSTREAM_ERROR)

    async def _request_with_safe_redirects(
        self,
        client: httpx.AsyncClient,
        url: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        current_url = url
        current_params = params
        for redirect_count in range(_MAX_REDIRECTS + 1):
            host = self._validate_target_url(current_url)
            include_auth = host == self._base_host
            response = await client.get(
                current_url,
                params=current_params,
                headers=self._build_headers(include_auth=include_auth),
            )
            if response.status_code not in {301, 302, 303, 307, 308}:
                return response

            location = response.headers.get("location")
            if not location or redirect_count >= _MAX_REDIRECTS:
                raise PRLensError(
                    ErrorCode.GITHUB_UPSTREAM_ERROR,
                    "GitHub returned an invalid or excessive redirect chain.",
                )
            current_url = urljoin(current_url, location)
            self._validate_target_url(current_url)
            current_params = None

        raise PRLensError(ErrorCode.GITHUB_UPSTREAM_ERROR)

    async def fetch_pr_metadata(self, parsed_url: ParsedPrUrl) -> PRMetadata:
        """Fetch public PR metadata from GitHub REST API."""
        path = f"repos/{parsed_url.owner}/{parsed_url.repo}/pulls/{parsed_url.pull_number}"
        data = await self._get_json(path)
        if not isinstance(data, dict):
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "Unexpected PR metadata response shape from GitHub.",
            )

        raw_user = data.get("user")
        raw_base = data.get("base")
        raw_head = data.get("head")
        user_obj: dict[str, Any] = raw_user if isinstance(raw_user, dict) else {}
        base_obj: dict[str, Any] = raw_base if isinstance(raw_base, dict) else {}
        head_obj: dict[str, Any] = raw_head if isinstance(raw_head, dict) else {}

        return PRMetadata(
            pr_ref=parsed_url.pr_ref,
            url=parsed_url.canonical_url,
            title=str(data.get("title") or f"Pull Request #{parsed_url.pull_number}"),
            description=str(data.get("body") or ""),
            author=str(user_obj.get("login") or "unknown"),
            repo=f"{parsed_url.owner}/{parsed_url.repo}",
            number=parsed_url.pull_number,
            base_ref=str(base_obj.get("ref") or "main"),
            head_ref=str(head_obj.get("ref") or "HEAD"),
            head_sha=str(head_obj.get("sha") or "unknown"),
            additions=int(data.get("additions") or 0),
            deletions=int(data.get("deletions") or 0),
            changed_files=int(data.get("changed_files") or 0),
            is_sample=False,
        )

    async def fetch_pr_files(
        self,
        parsed_url: ParsedPrUrl,
        *,
        max_pages: int = _MAX_FETCH_PAGES,
    ) -> list[RawChangedFile]:
        """Fetch changed PR files and patches across bounded GitHub pagination pages."""
        files: list[RawChangedFile] = []
        path = f"repos/{parsed_url.owner}/{parsed_url.repo}/pulls/{parsed_url.pull_number}/files"

        for page in range(1, max_pages + 1):
            batch = await self._get_json(path, params={"per_page": _PER_PAGE, "page": page})
            if not isinstance(batch, list):
                raise PRLensError(
                    ErrorCode.GITHUB_UPSTREAM_ERROR,
                    "Unexpected PR files response shape from GitHub.",
                )

            for item in batch:
                if not isinstance(item, dict) or not item.get("filename"):
                    continue
                files.append(
                    RawChangedFile(
                        path=str(item["filename"]),
                        previous_path=(
                            str(item["previous_filename"])
                            if item.get("previous_filename")
                            else None
                        ),
                        status=str(item.get("status") or "changed"),
                        additions=int(item.get("additions") or 0),
                        deletions=int(item.get("deletions") or 0),
                        patch=item["patch"] if isinstance(item.get("patch"), str) else None,
                    )
                )

            if len(batch) < _PER_PAGE:
                break

        return files

    async def fetch_pr(self, parsed_url: ParsedPrUrl) -> tuple[PRMetadata, list[RawChangedFile]]:
        """Fetch PR metadata and changed files concurrently."""
        metadata, files = await asyncio.gather(
            self.fetch_pr_metadata(parsed_url),
            self.fetch_pr_files(parsed_url),
        )
        return metadata, files

    async def fetch_file_content(
        self,
        parsed_url: ParsedPrUrl,
        file_path: str,
        ref: str,
        *,
        max_bytes: int = _MAX_CONTEXT_FILE_BYTES,
    ) -> str | None:
        """Fetch bounded UTF-8 file contents at a specific commit SHA for context enrichment.

        Returns `None` if the file exceeds `max_bytes`, is binary/non-base64, or is unavailable.
        """
        encoded_path = quote(file_path.lstrip("/"), safe="/")
        api_path = f"repos/{parsed_url.owner}/{parsed_url.repo}/contents/{encoded_path}"
        try:
            data = await self._get_json(api_path, params={"ref": ref})
        except PRLensError as exc:
            if exc.code in {ErrorCode.PR_NOT_FOUND, ErrorCode.PR_ACCESS_DENIED}:
                return None
            raise

        if not isinstance(data, dict):
            return None
        size = int(data.get("size") or 0)
        if size > max_bytes or data.get("encoding") != "base64":
            return None

        raw_b64 = data.get("content")
        if not isinstance(raw_b64, str):
            return None
        try:
            decoded = base64.b64decode(raw_b64)
            if len(decoded) > max_bytes or b"\x00" in decoded:
                return None
            return decoded.decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return None
