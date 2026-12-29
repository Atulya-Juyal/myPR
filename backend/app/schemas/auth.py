"""Pydantic schemas for GitHub App authentication, user repos, and pull requests."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class AuthUser(BaseModel):
    """Public profile fields of the signed-in GitHub user."""

    model_config = ConfigDict(frozen=True)

    id: int
    github_user_id: int
    login: str
    name: str | None = None
    avatar_url: str | None = None


class AuthStatusResponse(BaseModel):
    """Returned by `GET /api/auth/status` for both signed-out and signed-in browsers."""

    model_config = ConfigDict(frozen=True)

    enabled: bool
    authenticated: bool
    user: AuthUser | None = None
    csrf_token: str | None = None
    app_install_url: str | None = None


class GitHubRepoItem(BaseModel):
    """Normalized repository summary accessible to the signed-in user."""

    model_config = ConfigDict(frozen=True)

    id: int
    full_name: str
    owner: str
    name: str
    private: bool
    description: str | None = None
    default_branch: str = "main"
    html_url: str
    updated_at: str | None = None
    open_issues_count: int = 0


class GitHubRepoListResponse(BaseModel):
    """Response for `GET /api/github/repos`."""

    model_config = ConfigDict(frozen=True)

    repos: list[GitHubRepoItem] = Field(default_factory=list)
    installations_connected: int = 0
    app_install_url: str | None = None


class GitHubPullItem(BaseModel):
    """Normalized open/closed pull request entry for a selected repository."""

    model_config = ConfigDict(frozen=True)

    number: int
    title: str
    state: str
    draft: bool = False
    author: str
    author_avatar_url: str | None = None
    repo: str
    base_ref: str
    head_ref: str
    head_sha: str
    html_url: str
    updated_at: str | None = None


class GitHubPullListResponse(BaseModel):
    """Response for `GET /api/github/repos/{owner}/{repo}/pulls`."""

    model_config = ConfigDict(frozen=True)

    repo: str
    pulls: list[GitHubPullItem] = Field(default_factory=list)
