"""GitHub PR review publishing client (Option B: review comments + suggestion blocks only)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.observability.errors import ErrorCode, PRLensError
from app.observability.logging import get_logger
from app.schemas.publish import PublishFindingInput
from app.schemas.review import ReviewVerdict

logger = get_logger(__name__)

_DEFAULT_ALLOWED_HOSTS: frozenset[str] = frozenset({"api.github.com"})
_REVIEW_MARKER = "<!-- mypr:review -->"


@dataclass(frozen=True, slots=True)
class PublishReviewResult:
    """Normalized outcome of publishing a batched pull request review to GitHub."""

    review_id: int
    html_url: str
    event_posted: ReviewVerdict
    verdict_downgraded: bool
    inline_comments_posted: int
    fallback_comments_count: int
    commit_id: str


def _can_anchor_inline(finding: PublishFindingInput) -> bool:
    return not finding.is_file_level and finding.line_start is not None


def _format_patch_block(patch: str, *, as_suggestion: bool) -> str:
    cleaned = patch.rstrip("\n")
    if as_suggestion and "```" not in cleaned:
        return f"```suggestion\n{cleaned}\n```"
    fence = "````" if "```" in cleaned else "```"
    label = "**Suggested fix:**\n"
    return f"{label}{fence}\n{cleaned}\n{fence}"


def format_inline_comment_body(finding: PublishFindingInput) -> str:
    """Format a finding as a crisp GitHub inline comment with optional suggestion block."""
    sev = finding.severity.upper()
    cat = finding.category.upper()
    parts = [f"**[{sev} · {cat}] {finding.title}**", finding.explanation.strip()]
    if finding.suggested_patch and finding.suggested_patch.strip():
        parts.append(_format_patch_block(finding.suggested_patch, as_suggestion=True))
    return "\n\n".join(parts)


def _format_summary_finding(finding: PublishFindingInput) -> str:
    location = f"`{finding.file_path}`"
    if finding.line_start is not None:
        if finding.line_end is not None and finding.line_end > finding.line_start:
            location = f"`{finding.file_path}:{finding.line_start}-{finding.line_end}`"
        else:
            location = f"`{finding.file_path}:{finding.line_start}`"
    sev = finding.severity.upper()
    cat = finding.category.upper()
    header = f"- **[{sev} · {cat}] {finding.title}** ({location})"
    parts = [f"{header}\n\n  {finding.explanation.strip()}"]
    if finding.suggested_patch and finding.suggested_patch.strip():
        block = _format_patch_block(finding.suggested_patch, as_suggestion=False)
        indented = "\n".join(f"  {line}" if line else "" for line in block.splitlines())
        parts.append(indented)
    return "\n\n".join(parts)


def build_review_body(
    *,
    summary: str,
    risk_score: int | None,
    summary_findings: list[PublishFindingInput],
    stale_fallback: bool = False,
) -> str:
    """Assemble the top-level batched review body with optional unanchored/fallback findings."""
    sections = [_REVIEW_MARKER, summary.strip()]
    if risk_score is not None:
        sections.append(f"**Risk Score:** `{risk_score}/100`")

    if summary_findings:
        heading = (
            "### Additional findings (included in summary because diff lines moved)"
            if stale_fallback
            else "### File-level & additional findings"
        )
        rendered = "\n\n".join(_format_summary_finding(f) for f in summary_findings)
        sections.append(f"{heading}\n\n{rendered}")

    sections.append("_Reviewed with **myPR**._")
    return "\n\n".join(sections)


def build_inline_comment_payload(finding: PublishFindingInput) -> dict[str, Any]:
    """Build a single GitHub PR review comment object (supports single & multi-line)."""
    assert finding.line_start is not None
    payload: dict[str, Any] = {
        "path": finding.file_path,
        "body": format_inline_comment_body(finding),
        "side": finding.side,
    }
    if finding.line_end is not None and finding.line_end > finding.line_start:
        payload["start_line"] = finding.line_start
        payload["start_side"] = finding.side
        payload["line"] = finding.line_end
    else:
        payload["line"] = finding.line_start
    return payload


def _extract_error_message(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return response.text[:300]
    if not isinstance(data, dict):
        return ""
    msg = str(data.get("message") or "")
    errors = data.get("errors")
    if isinstance(errors, list) and errors:
        detail = "; ".join(str(item) for item in errors[:3])
        return f"{msg}: {detail}" if msg else detail
    return msg


class GitHubReviewWriter:
    """Publishes batched PR reviews with native GitHub suggestion blocks (no direct commits)."""

    def __init__(
        self,
        *,
        api_base_url: str = "https://api.github.com",
        timeout_seconds: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
        allowed_hosts: frozenset[str] | None = None,
    ) -> None:
        self._api_base_url = api_base_url.rstrip("/")
        self._timeout = httpx.Timeout(timeout_seconds, connect=min(5.0, timeout_seconds))
        self._transport = transport

        hosts = set(_DEFAULT_ALLOWED_HOSTS)
        hostname = (urlsplit(self._api_base_url).hostname or "").lower()
        if hostname:
            hosts.add(hostname)
        self._allowed_hosts: frozenset[str] = (
            allowed_hosts if allowed_hosts is not None else frozenset(hosts)
        )

    def _validate_url(self, url: str) -> None:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or host not in self._allowed_hosts:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "Blocked request to disallowed GitHub host.",
                retryable=False,
            )

    def _headers(self, access_token: str) -> dict[str, str]:
        return {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Authorization": f"Bearer {access_token}",
            "User-Agent": "mypr-app/0.1",
        }

    async def _request(
        self,
        method: str,
        path: str,
        *,
        access_token: str,
        json_body: dict[str, Any] | None = None,
    ) -> httpx.Response:
        url = f"{self._api_base_url}/{path.lstrip('/')}"
        self._validate_url(url)
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                return await client.request(
                    method,
                    url,
                    headers=self._headers(access_token),
                    json=json_body,
                )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "Could not reach GitHub API while publishing the review.",
            ) from exc

    def _raise_for_common_status(self, response: httpx.Response) -> None:
        if response.status_code == 401:
            raise PRLensError(ErrorCode.GITHUB_AUTH_FAILED)
        if response.status_code == 404:
            raise PRLensError(ErrorCode.PR_NOT_FOUND)
        if response.status_code == 403:
            if response.headers.get("x-ratelimit-remaining") == "0":
                raise PRLensError(ErrorCode.GITHUB_RATE_LIMITED)
            raise PRLensError(
                ErrorCode.PR_ACCESS_DENIED,
                "You do not have permission to post reviews on this pull request.",
            )
        if response.status_code >= 500:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                f"GitHub API returned status {response.status_code}.",
            )

    async def _fetch_pr_head_and_author(
        self,
        access_token: str,
        *,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> tuple[str, str]:
        response = await self._request(
            "GET",
            f"/repos/{owner}/{repo}/pulls/{pull_number}",
            access_token=access_token,
        )
        self._raise_for_common_status(response)
        if response.status_code >= 400:
            raise PRLensError(
                ErrorCode.GITHUB_PUBLISH_FAILED,
                _extract_error_message(response) or "Unable to inspect target pull request.",
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "GitHub API returned malformed JSON.",
            ) from exc
        if not isinstance(data, dict):
            raise PRLensError(ErrorCode.GITHUB_UPSTREAM_ERROR)
        head = data.get("head")
        head_sha = str(head.get("sha") or "") if isinstance(head, dict) else ""
        user = data.get("user")
        author = str(user.get("login") or "") if isinstance(user, dict) else ""
        if not head_sha:
            raise PRLensError(ErrorCode.GITHUB_UPSTREAM_ERROR, "Missing PR head commit SHA.")
        return head_sha, author

    async def publish_review(
        self,
        *,
        access_token: str,
        reviewer_login: str,
        owner: str,
        repo: str,
        pull_number: int,
        event: ReviewVerdict,
        summary: str,
        risk_score: int | None,
        findings: list[PublishFindingInput],
        commit_id: str | None = None,
    ) -> PublishReviewResult:
        """Post one batched PR review with inline comments and graceful 422 fallback."""
        live_head_sha, pr_author = await self._fetch_pr_head_and_author(
            access_token,
            owner=owner,
            repo=repo,
            pull_number=pull_number,
        )
        target_commit_id = commit_id.strip() if commit_id and commit_id.strip() else live_head_sha

        effective_event: ReviewVerdict = event
        verdict_downgraded = False
        if (
            effective_event in {"APPROVE", "REQUEST_CHANGES"}
            and pr_author
            and pr_author.lower() == reviewer_login.lower()
        ):
            effective_event = "COMMENT"
            verdict_downgraded = True

        inline_findings = [f for f in findings if _can_anchor_inline(f)]
        body_findings = [f for f in findings if not _can_anchor_inline(f)]
        comments = [build_inline_comment_payload(f) for f in inline_findings]
        review_body = build_review_body(
            summary=summary,
            risk_score=risk_score,
            summary_findings=body_findings,
            stale_fallback=False,
        )

        payload: dict[str, Any] = {
            "commit_id": target_commit_id,
            "body": review_body,
            "event": effective_event,
        }
        if comments:
            payload["comments"] = comments

        path = f"/repos/{owner}/{repo}/pulls/{pull_number}/reviews"
        response = await self._request(
            "POST",
            path,
            access_token=access_token,
            json_body=payload,
        )
        self._raise_for_common_status(response)

        inline_posted = len(inline_findings)
        fallback_count = 0

        if response.status_code == 422:
            err_msg = _extract_error_message(response)
            err_lower = err_msg.lower()
            retried_event: ReviewVerdict = effective_event
            # GitHub rejects self-approval or self-requested changes on own PRs with 422.
            if (
                effective_event in {"APPROVE", "REQUEST_CHANGES"}
                and ("own pull request" in err_lower or "can not approve" in err_lower)
            ):
                retried_event = "COMMENT"
                verdict_downgraded = True

            if comments:
                logger.warning(
                    "github.publish.stale_anchor_fallback",
                    repo=f"{owner}/{repo}",
                    pull_number=pull_number,
                    inline_count=len(inline_findings),
                )
                fallback_body = build_review_body(
                    summary=summary,
                    risk_score=risk_score,
                    summary_findings=[*body_findings, *inline_findings],
                    stale_fallback=True,
                )
                fallback_payload: dict[str, Any] = {
                    "commit_id": live_head_sha,
                    "body": fallback_body,
                    "event": retried_event,
                }
                response = await self._request(
                    "POST",
                    path,
                    access_token=access_token,
                    json_body=fallback_payload,
                )
                self._raise_for_common_status(response)
                effective_event = retried_event
                inline_posted = 0
                fallback_count = len(inline_findings)
            elif retried_event != effective_event:
                payload["event"] = retried_event
                payload["commit_id"] = live_head_sha
                response = await self._request(
                    "POST",
                    path,
                    access_token=access_token,
                    json_body=payload,
                )
                self._raise_for_common_status(response)
                effective_event = retried_event

        if response.status_code not in {200, 201}:
            err_msg = _extract_error_message(response)
            raise PRLensError(
                ErrorCode.GITHUB_PUBLISH_FAILED,
                err_msg or f"GitHub rejected review with status {response.status_code}.",
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "GitHub API returned malformed JSON after posting review.",
            ) from exc

        if not isinstance(data, dict) or not data.get("id"):
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "GitHub response did not include a review ID.",
            )

        html_url = str(
            data.get("html_url")
            or f"https://github.com/{owner}/{repo}/pull/{pull_number}"
        )
        return PublishReviewResult(
            review_id=int(data["id"]),
            html_url=html_url,
            event_posted=effective_event,
            verdict_downgraded=verdict_downgraded,
            inline_comments_posted=inline_posted,
            fallback_comments_count=fallback_count,
            commit_id=live_head_sha if fallback_count > 0 else target_commit_id,
        )
