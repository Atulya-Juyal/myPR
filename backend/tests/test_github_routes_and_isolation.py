"""Tests for authenticated GitHub repo/PR endpoints, CORS parsing, and cache isolation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from app.config import Settings
from app.db.models import User, UserSession
from app.db.session import DatabaseManager
from app.main import create_app
from app.services.cache import make_review_cache_key
from app.services.crypto import TokenCipher, hash_token
from app.services.github_app import GitHubAppClient


def test_allowed_origins_parses_json_single_csv_and_empty(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", '["https://a.example","https://b.example"]')
    assert Settings(_env_file=None).allowed_origins == ["https://a.example", "https://b.example"]

    monkeypatch.setenv("ALLOWED_ORIGINS", "https://mypr-frontend.onrender.com")
    assert Settings(_env_file=None).allowed_origins == ["https://mypr-frontend.onrender.com"]

    monkeypatch.setenv("ALLOWED_ORIGINS", "https://a.example, https://b.example")
    assert Settings(_env_file=None).allowed_origins == ["https://a.example", "https://b.example"]

    monkeypatch.setenv("ALLOWED_ORIGINS", "")
    assert Settings(_env_file=None).allowed_origins == []


def test_cache_key_isolates_users_and_anonymous_public_scope():
    k_pub = make_review_cache_key(
        pr_ref="org/private#1", head_sha="abc", prompt_version="v1", scope="public"
    )
    k_u1 = make_review_cache_key(
        pr_ref="org/private#1", head_sha="abc", prompt_version="v1", scope="user:1"
    )
    k_u2 = make_review_cache_key(
        pr_ref="org/private#1", head_sha="abc", prompt_version="v1", scope="user:2"
    )
    assert len({k_pub, k_u1, k_u2}) == 3


async def test_github_repos_and_pulls_endpoints_require_auth_and_validate_paths(tmp_path):
    db_file = tmp_path / "gh_routes.sqlite"
    db = DatabaseManager(f"sqlite+aiosqlite:///{db_file}")
    await db.create_tables()

    secret = "test-gh-routes-secret"
    cipher = TokenCipher(secret)
    raw_session = "opaque-session-token-123"

    async with db.session_factory() as db_sess:
        user = User(github_user_id=42, login="octo", name="Octo")
        db_sess.add(user)
        await db_sess.flush()
        db_sess.add(
            UserSession(
                id_hash=hash_token(raw_session),
                user_id=user.id,
                csrf_token="csrf-123",
                enc_access_token=cipher.encrypt("ghu_valid_token"),
                expires_at=datetime.now(UTC) + timedelta(hours=2),
            )
        )
        await db_sess.commit()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == "Bearer ghu_valid_token"
        if request.url.path == "/user/repos":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 101,
                        "full_name": "octo/secret-service",
                        "name": "secret-service",
                        "owner": {"login": "octo"},
                        "private": True,
                        "description": "Private backend",
                        "default_branch": "main",
                        "html_url": "https://github.com/octo/secret-service",
                        "updated_at": "2026-12-30T00:00:00Z",
                        "open_issues_count": 2,
                    }
                ],
            )
        if request.url.path == "/user/installations":
            return httpx.Response(200, json={"total_count": 1, "installations": [{"id": 7}]})
        if request.url.path == "/repos/octo/secret-service/pulls":
            return httpx.Response(
                200,
                json=[
                    {
                        "number": 12,
                        "title": "Fix auth bug",
                        "state": "open",
                        "draft": False,
                        "user": {"login": "octo", "avatar_url": "https://example.com/a.png"},
                        "base": {"ref": "main"},
                        "head": {"ref": "fix/auth", "sha": "deadbeef"},
                        "html_url": "https://github.com/octo/secret-service/pull/12",
                        "updated_at": "2026-12-30T01:00:00Z",
                    }
                ],
            )
        return httpx.Response(404)

    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file}",
        session_secret_key=secret,
        github_app_client_id="Iv1.testclient",
        github_app_client_secret="test-secret",
        github_app_slug="mypr-app",
    )
    gh_app = GitHubAppClient(
        client_id="Iv1.testclient",
        client_secret="test-secret",
        transport=httpx.MockTransport(handler),
    )
    app = create_app(settings, github_app_client=gh_app, db_manager=db)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        unauth = await ac.get("/api/github/repos")
        assert unauth.status_code == 401

        ac.cookies.set(settings.session_cookie_name, raw_session)
        repos_res = await ac.get("/api/github/repos")
        assert repos_res.status_code == 200
        repos_body = repos_res.json()
        assert repos_body["installations_connected"] == 1
        assert repos_body["repos"][0]["full_name"] == "octo/secret-service"
        assert repos_body["repos"][0]["private"] is True

        pulls_res = await ac.get("/api/github/repos/octo/secret-service/pulls")
        assert pulls_res.status_code == 200
        assert pulls_res.json()["pulls"][0]["number"] == 12

        bad_res = await ac.get("/api/github/repos/../secret-service/pulls")
        assert bad_res.status_code in {404, 422}

    await db.dispose()
