"""Async GitHub App OAuth, JWT signing, installation token, and repo/PR client."""

from __future__ import annotations

import contextlib
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
import jwt

from app.observability.errors import ErrorCode, PRLensError
from app.observability.logging import get_logger
from app.schemas.auth import GitHubPullItem, GitHubRepoItem

logger = get_logger(__name__)

_DEFAULT_ALLOWED_HOSTS: frozenset[str] = frozenset({"github.com", "api.github.com"})
_TOKEN_REFRESH_MARGIN_SECONDS = 300


@dataclass(frozen=True, slots=True)
class OAuthTokenBundle:
    """User-scoped GitHub App OAuth token bundle returned on code exchange or refresh."""

    access_token: str
    refresh_token: str | None = None
    expires_at: datetime | None = None
    refresh_expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class GitHubUserProfile:
    """Normalized GitHub user profile fetched with a user access token."""

    github_user_id: int
    login: str
    name: str | None
    avatar_url: str | None
    email: str | None


@dataclass(frozen=True, slots=True)
class _CachedInstallToken:
    token: str
    expires_epoch: float


class GitHubAppClient:
    """Handles GitHub App user OAuth, App JWT minting, and authenticated repo/PR reads."""

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        app_id: str | None = None,
        private_key_pem: str | None = None,
        api_base_url: str = "https://api.github.com",
        web_base_url: str = "https://github.com",
        timeout_seconds: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
        allowed_hosts: frozenset[str] | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._app_id = app_id
        self._private_key_pem = private_key_pem
        self._api_base_url = api_base_url.rstrip("/")
        self._web_base_url = web_base_url.rstrip("/")
        self._timeout = httpx.Timeout(timeout_seconds, connect=min(5.0, timeout_seconds))
        self._transport = transport

        hosts = set(_DEFAULT_ALLOWED_HOSTS)
        for base in (self._api_base_url, self._web_base_url):
            hostname = (urlsplit(base).hostname or "").lower()
            if hostname:
                hosts.add(hostname)
        self._allowed_hosts: frozenset[str] = (
            allowed_hosts if allowed_hosts is not None else frozenset(hosts)
        )
        self._install_lock = threading.Lock()
        self._install_tokens: dict[int, _CachedInstallToken] = {}

    def _validate_url(self, url: str) -> None:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or host not in self._allowed_hosts:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "Blocked request to disallowed GitHub host.",
                retryable=False,
            )

    def _api_headers(self, token: str) -> dict[str, str]:
        return {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Authorization": f"Bearer {token}",
            "User-Agent": "mypr-app/0.1",
        }

    def build_authorize_url(self, *, state: str, redirect_uri: str | None = None) -> str:
        """Build the GitHub App user-authorization redirect URL."""
        params: dict[str, str] = {
            "client_id": self._client_id,
            "state": state,
        }
        if redirect_uri:
            params["redirect_uri"] = redirect_uri
        return f"{self._web_base_url}/login/oauth/authorize?{urlencode(params)}"

    def _parse_token_bundle(self, data: dict[str, Any]) -> OAuthTokenBundle:
        access_token = data.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            error_desc = str(data.get("error_description") or data.get("error") or "no token")
            logger.warning("github.oauth.exchange_failed", reason=error_desc)
            raise PRLensError(ErrorCode.GITHUB_AUTH_FAILED)

        now = datetime.now(UTC)
        raw_refresh = data.get("refresh_token")
        refresh_token = raw_refresh if isinstance(raw_refresh, str) and raw_refresh else None

        expires_at: datetime | None = None
        expires_in = data.get("expires_in")
        if (
            not isinstance(expires_in, bool)
            and isinstance(expires_in, int | float)
            and expires_in > 0
        ):
            expires_at = now + timedelta(seconds=float(expires_in))

        refresh_expires_at: datetime | None = None
        refresh_expires_in = data.get("refresh_token_expires_in")
        if (
            not isinstance(refresh_expires_in, bool)
            and isinstance(refresh_expires_in, int | float)
            and refresh_expires_in > 0
        ):
            refresh_expires_at = now + timedelta(seconds=float(refresh_expires_in))

        return OAuthTokenBundle(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at,
            refresh_expires_at=refresh_expires_at,
        )

    async def _post_oauth_token(self, payload: dict[str, str]) -> OAuthTokenBundle:
        url = f"{self._web_base_url}/login/oauth/access_token"
        self._validate_url(url)
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    url,
                    data=payload,
                    headers={
                        "Accept": "application/json",
                        "User-Agent": "mypr-app/0.1",
                    },
                )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "Could not reach GitHub OAuth endpoint.",
            ) from exc

        if response.status_code != 200:
            raise PRLensError(ErrorCode.GITHUB_AUTH_FAILED)

        try:
            data = response.json()
        except ValueError as exc:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "GitHub OAuth returned malformed JSON.",
            ) from exc

        if not isinstance(data, dict):
            raise PRLensError(ErrorCode.GITHUB_AUTH_FAILED)
        return self._parse_token_bundle(data)

    async def exchange_code_for_tokens(
        self,
        *,
        code: str,
        redirect_uri: str | None = None,
    ) -> OAuthTokenBundle:
        """Exchange a temporary GitHub OAuth authorization code for user tokens."""
        payload = {
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "code": code,
        }
        if redirect_uri:
            payload["redirect_uri"] = redirect_uri
        return await self._post_oauth_token(payload)

    async def refresh_user_tokens(self, *, refresh_token: str) -> OAuthTokenBundle:
        """Refresh an expiring GitHub App user access token."""
        return await self._post_oauth_token(
            {
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            }
        )

    async def _api_get(
        self,
        path: str,
        *,
        token: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self._api_base_url}/{path.lstrip('/')}"
        self._validate_url(url)
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                response = await client.get(
                    url,
                    params=params,
                    headers=self._api_headers(token),
                )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "Timed out contacting GitHub API.",
            ) from exc

        if response.status_code == 401:
            raise PRLensError(ErrorCode.GITHUB_AUTH_FAILED)
        if response.status_code == 404:
            raise PRLensError(ErrorCode.PR_NOT_FOUND)
        if response.status_code == 403:
            if response.headers.get("x-ratelimit-remaining") == "0":
                raise PRLensError(ErrorCode.GITHUB_RATE_LIMITED)
            raise PRLensError(ErrorCode.PR_ACCESS_DENIED)
        if response.status_code >= 400:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                f"GitHub API returned status {response.status_code}.",
            )

        try:
            return response.json()
        except ValueError as exc:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "GitHub API returned malformed JSON.",
            ) from exc

    async def fetch_authenticated_user(self, access_token: str) -> GitHubUserProfile:
        """Fetch profile identity for the given user access token."""
        data = await self._api_get("/user", token=access_token)
        if not isinstance(data, dict) or not data.get("id") or not data.get("login"):
            raise PRLensError(ErrorCode.GITHUB_AUTH_FAILED)
        return GitHubUserProfile(
            github_user_id=int(data["id"]),
            login=str(data["login"]),
            name=str(data["name"]) if isinstance(data.get("name"), str) else None,
            avatar_url=(
                str(data["avatar_url"]) if isinstance(data.get("avatar_url"), str) else None
            ),
            email=str(data["email"]) if isinstance(data.get("email"), str) else None,
        )

    async def fetch_user_repos(
        self,
        access_token: str,
        *,
        per_page: int = 50,
    ) -> list[GitHubRepoItem]:
        """List repositories accessible to the signed-in user (public & private)."""
        data = await self._api_get(
            "/user/repos",
            token=access_token,
            params={"sort": "updated", "direction": "desc", "per_page": min(per_page, 100)},
        )
        if not isinstance(data, list):
            raise PRLensError(ErrorCode.GITHUB_UPSTREAM_ERROR)

        repos: list[GitHubRepoItem] = []
        for item in data:
            if not isinstance(item, dict) or not item.get("full_name") or not item.get("name"):
                continue
            raw_owner = item.get("owner")
            owner_login = (
                str(raw_owner.get("login"))
                if isinstance(raw_owner, dict) and raw_owner.get("login")
                else str(item["full_name"]).split("/")[0]
            )
            repos.append(
                GitHubRepoItem(
                    id=int(item.get("id") or 0),
                    full_name=str(item["full_name"]),
                    owner=owner_login,
                    name=str(item["name"]),
                    private=bool(item.get("private")),
                    description=(
                        str(item["description"])
                        if isinstance(item.get("description"), str)
                        else None
                    ),
                    default_branch=str(item.get("default_branch") or "main"),
                    html_url=str(item.get("html_url") or ""),
                    updated_at=(
                        str(item["updated_at"]) if isinstance(item.get("updated_at"), str) else None
                    ),
                    open_issues_count=int(item.get("open_issues_count") or 0),
                )
            )
        return repos

    async def fetch_user_installations_count(self, access_token: str) -> int:
        """Return count of GitHub App installations visible to the user (best-effort)."""
        try:
            data = await self._api_get("/user/installations", token=access_token)
        except PRLensError:
            return 0
        if not isinstance(data, dict):
            return 0
        if isinstance(data.get("total_count"), int):
            return int(data["total_count"])
        raw_list = data.get("installations")
        return len(raw_list) if isinstance(raw_list, list) else 0

    async def list_repo_pulls(
        self,
        access_token: str,
        *,
        owner: str,
        repo: str,
        state: str = "open",
        per_page: int = 30,
    ) -> list[GitHubPullItem]:
        """List pull requests for a specific repository using the user's token."""
        data = await self._api_get(
            f"/repos/{owner}/{repo}/pulls",
            token=access_token,
            params={"state": state, "sort": "updated", "direction": "desc", "per_page": per_page},
        )
        if not isinstance(data, list):
            raise PRLensError(ErrorCode.GITHUB_UPSTREAM_ERROR)

        pulls: list[GitHubPullItem] = []
        for item in data:
            if not isinstance(item, dict) or not item.get("number"):
                continue
            raw_user = item.get("user")
            user_obj = raw_user if isinstance(raw_user, dict) else {}
            raw_base = item.get("base")
            base_obj = raw_base if isinstance(raw_base, dict) else {}
            raw_head = item.get("head")
            head_obj = raw_head if isinstance(raw_head, dict) else {}
            pulls.append(
                GitHubPullItem(
                    number=int(item["number"]),
                    title=str(item.get("title") or f"PR #{item['number']}"),
                    state=str(item.get("state") or state),
                    draft=bool(item.get("draft")),
                    author=str(user_obj.get("login") or "unknown"),
                    author_avatar_url=(
                        str(user_obj["avatar_url"])
                        if isinstance(user_obj.get("avatar_url"), str)
                        else None
                    ),
                    repo=f"{owner}/{repo}",
                    base_ref=str(base_obj.get("ref") or "main"),
                    head_ref=str(head_obj.get("ref") or "HEAD"),
                    head_sha=str(head_obj.get("sha") or "unknown"),
                    html_url=str(item.get("html_url") or ""),
                    updated_at=(
                        str(item["updated_at"]) if isinstance(item.get("updated_at"), str) else None
                    ),
                )
            )
        return pulls

    def build_app_jwt(self) -> str:
        """Sign a short-lived RS256 GitHub App JWT (valid 9 minutes, backdated 60s)."""
        if not self._app_id or not self._private_key_pem:
            raise PRLensError(ErrorCode.AUTH_NOT_CONFIGURED)
        now = int(time.time())
        payload = {
            "iat": now - 60,
            "exp": now + 540,
            "iss": self._app_id,
        }
        token: str = jwt.encode(payload, self._private_key_pem, algorithm="RS256")
        return token

    async def mint_installation_token(self, installation_id: int) -> str:
        """Exchange App JWT for a cached per-installation access token (auto-refreshed)."""
        now_epoch = time.time()
        with self._install_lock:
            cached = self._install_tokens.get(installation_id)
            if (
                cached is not None
                and now_epoch < cached.expires_epoch - _TOKEN_REFRESH_MARGIN_SECONDS
            ):
                return cached.token

        app_jwt = self.build_app_jwt()
        url = f"{self._api_base_url}/app/installations/{installation_id}/access_tokens"
        self._validate_url(url)
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                response = await client.post(url, headers=self._api_headers(app_jwt))
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise PRLensError(
                ErrorCode.GITHUB_UPSTREAM_ERROR,
                "Timed out minting GitHub installation token.",
            ) from exc

        if response.status_code not in {200, 201}:
            raise PRLensError(ErrorCode.GITHUB_AUTH_FAILED)

        data = response.json()
        token = data.get("token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token:
            raise PRLensError(ErrorCode.GITHUB_AUTH_FAILED)

        # GitHub installation tokens live 1 hour; parse expires_at when supplied.
        expires_epoch = now_epoch + 3600
        raw_exp = data.get("expires_at")
        if isinstance(raw_exp, str):
            with contextlib.suppress(ValueError):
                expires_epoch = datetime.fromisoformat(raw_exp.replace("Z", "+00:00")).timestamp()

        with self._install_lock:
            self._install_tokens[installation_id] = _CachedInstallToken(
                token=token,
                expires_epoch=expires_epoch,
            )
        return token
