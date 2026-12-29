"""Authenticated GitHub repository and pull request listing endpoints."""

from __future__ import annotations

import re

from fastapi import APIRouter, Query, Request

from app.api.deps_auth import require_session
from app.config import Settings
from app.observability.errors import ErrorCode, PRLensError
from app.schemas.auth import GitHubPullListResponse, GitHubRepoListResponse
from app.services.github_app import GitHubAppClient

router = APIRouter(prefix="/api/github", tags=["github"])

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
