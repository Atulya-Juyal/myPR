"""Authenticated GitHub repository and pull request listing endpoints."""

from __future__ import annotations

import re

from fastapi import APIRouter, Query, Request

from app.api.deps_auth import require_session, verify_csrf
from app.config import Settings
from app.observability.errors import ErrorCode, PRLensError
from app.observability.logging import get_logger
from app.schemas.auth import GitHubPullListResponse, GitHubRepoListResponse
from app.schemas.publish import PublishReviewRequest, PublishReviewResponse
from app.services.github_app import GitHubAppClient
from app.services.github_writer import GitHubReviewWriter

router = APIRouter(prefix="/api/github", tags=["github"])
logger = get_logger(__name__)

_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


def _validate_repo_segment(value: str) -> str:
    if not _SEGMENT_RE.match(value) or value in {".", ".."}:
        raise PRLensError(ErrorCode.INVALID_REQUEST, "Invalid GitHub owner or repository name.")
    return value


@router.get("/repos", response_model=GitHubRepoListResponse)
async def list_user_repos(
    request: Request,
    per_page: int = Query(default=50, ge=1, le=100),
) -> GitHubRepoListResponse:
    """List public and private repositories accessible to the signed-in GitHub user."""
    session = await require_session(request)
    settings: Settings = request.app.state.settings
    github_app: GitHubAppClient | None = request.app.state.github_app
    if github_app is None:
        raise PRLensError(ErrorCode.AUTH_NOT_CONFIGURED)

    repos = await github_app.fetch_user_repos(session.access_token, per_page=per_page)
    installations_count = await github_app.fetch_user_installations_count(session.access_token)
    return GitHubRepoListResponse(
        repos=repos,
        installations_connected=installations_count,
        app_install_url=settings.github_app_install_url,
    )


@router.get("/repos/{owner}/{repo}/pulls", response_model=GitHubPullListResponse)
async def list_repo_pulls(
    owner: str,
    repo: str,
    request: Request,
    state: str = Query(default="open", pattern="^(open|closed|all)$"),
    per_page: int = Query(default=30, ge=1, le=50),
) -> GitHubPullListResponse:
    """List pull requests for a repository accessible to the signed-in GitHub user."""
    safe_owner = _validate_repo_segment(owner)
    safe_repo = _validate_repo_segment(repo)

    session = await require_session(request)
    github_app: GitHubAppClient | None = request.app.state.github_app
    if github_app is None:
        raise PRLensError(ErrorCode.AUTH_NOT_CONFIGURED)

    pulls = await github_app.list_repo_pulls(
        session.access_token,
        owner=safe_owner,
        repo=safe_repo,
        state=state,
        per_page=per_page,
    )
    return GitHubPullListResponse(repo=f"{safe_owner}/{safe_repo}", pulls=pulls)


def _split_repo_full_name(full_name: str) -> tuple[str, str]:
    parts = full_name.strip().split("/")
    if len(parts) != 2:
        raise PRLensError(
            ErrorCode.INVALID_REQUEST,
            "Expected repository name in owner/repo format.",
        )
    return _validate_repo_segment(parts[0]), _validate_repo_segment(parts[1])


@router.post("/reviews/publish", response_model=PublishReviewResponse)
async def publish_review(
    body: PublishReviewRequest,
    request: Request,
) -> PublishReviewResponse:
    """Publish a batched review with native GitHub suggestion blocks (CSRF-protected)."""
    session = await require_session(request)
    verify_csrf(request, session)
    safe_owner, safe_repo = _split_repo_full_name(body.repo)

    settings: Settings = request.app.state.settings
    writer: GitHubReviewWriter | None = getattr(request.app.state, "github_writer", None)
    if writer is None:
        writer = GitHubReviewWriter(api_base_url=settings.github_api_base_url)

    result = await writer.publish_review(
        access_token=session.access_token,
        reviewer_login=session.user.login,
        owner=safe_owner,
        repo=safe_repo,
        pull_number=body.pull_number,
        event=body.event,
        summary=body.summary,
        risk_score=body.risk_score,
        findings=body.findings,
        commit_id=body.commit_id,
    )
    logger.info(
        "github.review.published",
        repo=f"{safe_owner}/{safe_repo}",
        pull_number=body.pull_number,
        event_posted=result.event_posted,
        verdict_downgraded=result.verdict_downgraded,
        inline_comments_posted=result.inline_comments_posted,
        fallback_comments_count=result.fallback_comments_count,
    )

    if result.fallback_comments_count > 0:
        message = (
            "Review posted — diff lines had changed, so inline findings were placed in "
            "the summary body to avoid losing them."
        )
    elif result.verdict_downgraded:
        message = (
            "Review posted as COMMENT because GitHub does not allow self-approval "
            "or requesting changes on your own pull request."
        )
    else:
        message = f"Review published to {safe_owner}/{safe_repo} #{body.pull_number}."

    return PublishReviewResponse(
        review_id=result.review_id,
        html_url=result.html_url,
        repo=f"{safe_owner}/{safe_repo}",
        pull_number=body.pull_number,
        event_posted=result.event_posted,
        verdict_downgraded=result.verdict_downgraded,
        inline_comments_posted=result.inline_comments_posted,
        fallback_comments_count=result.fallback_comments_count,
        commit_id=result.commit_id,
        message=message,
    )
