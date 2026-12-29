"""Unit and integration tests for token encryption, OAuth flow, refresh, and CSRF."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from app.api.deps_auth import effective_cookie_secure, safe_redirect_path
from app.config import Settings
from app.db.models import UserSession
from app.db.session import DatabaseManager, normalize_database_url
from app.main import create_app
from app.services.crypto import TokenCipher, hash_token
from app.services.github_app import GitHubAppClient
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select


def test_token_cipher_round_trip_and_tamper_rejection():
    cipher = TokenCipher("my-arbitrary-dev-secret-value")
    encrypted = cipher.encrypt("ghu_super_secret_token")
    assert "ghu_super_secret_token" not in encrypted
    assert cipher.decrypt(encrypted) == "ghu_super_secret_token"

    raw_fernet_key = Fernet.generate_key().decode("ascii")
    cipher2 = TokenCipher(raw_fernet_key)
    assert cipher2.decrypt(cipher2.encrypt("abc")) == "abc"

    with pytest.raises(ValueError, match="decrypt"):
        cipher2.decrypt(encrypted)


def test_hash_token_and_database_url_normalization():
    assert hash_token("abc") == hash_token("abc")
    assert hash_token("abc") != hash_token("abd")
    assert (
        normalize_database_url("postgres://user:pass@host/db")
        == "postgresql+asyncpg://user:pass@host/db"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host/db")
        == "postgresql+asyncpg://user:pass@host/db"
    )
    assert normalize_database_url("sqlite+aiosqlite:///:memory:") == "sqlite+aiosqlite:///:memory:"


def test_safe_redirect_path_blocks_open_redirects():
    assert safe_redirect_path("/") == "/"
    assert safe_redirect_path("/review?sample=auth-sql-injection") == (
        "/review?sample=auth-sql-injection"
    )
    assert safe_redirect_path("//evil.com") == "/"
    assert safe_redirect_path("https://evil.com/phish") == "/"
    assert safe_redirect_path("/\\evil.com") == "/"
    assert safe_redirect_path(None) == "/"


def test_cookie_secure_enforced_for_samesite_none():
    s = Settings(
        app_env="test",
        session_cookie_samesite="none",
        session_cookie_secure=False,
    )
    assert effective_cookie_secure(s) is True


def test_auth_status_reports_disabled_when_unconfigured(client: TestClient):
    res = client.get("/api/auth/status")
    assert res.status_code == 200
    body = res.json()
    assert body["enabled"] is False
    assert body["authenticated"] is False


async def test_full_github_oauth_login_refresh_and_csrf_logout(tmp_path):
    db_file = tmp_path / "auth_test.sqlite"
    db = DatabaseManager(f"sqlite+aiosqlite:///{db_file}")
    await db.create_tables()

    refresh_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal refresh_calls
        if request.url.path == "/login/oauth/access_token":
            body_text = request.content.decode("utf-8")
            if "grant_type=refresh_token" in body_text:
                refresh_calls += 1
                return httpx.Response(
                    200,
                    json={
                        "access_token": "ghu_refreshed_token",
                        "refresh_token": "ghr_refreshed_token",
                        "expires_in": 28800,
                        "refresh_token_expires_in": 15811200,
                    },
                )
            return httpx.Response(
                200,
                json={
                    "access_token": "ghu_initial_secret",
                    "refresh_token": "ghr_initial_secret",
                    "expires_in": 28800,
                    "refresh_token_expires_in": 15811200,
                },
            )
        if request.url.path == "/user":
            return httpx.Response(
                200,
                json={
                    "id": 999001,
                    "login": "atulya-dev",
                    "name": "Atulya",
                    "avatar_url": "https://avatars.githubusercontent.com/u/999001",
                    "email": "atulya@example.com",
                },
            )
        return httpx.Response(404, json={"message": "not found"})

    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file}",
        session_secret_key="test-session-secret-for-fernet",
        frontend_base_url="http://localhost:3000",
        github_app_client_id="Iv1.testclient",
        github_app_client_secret="test-client-secret",
        github_app_slug="mypr-test",
        allowed_origins=["http://localhost:3000"],
    )
    gh_app = GitHubAppClient(
        client_id="Iv1.testclient",
        client_secret="test-client-secret",
        transport=httpx.MockTransport(handler),
    )
    app = create_app(settings, github_app_client=gh_app, db_manager=db)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        follow_redirects=False,
    ) as ac:
        # 1. Login redirects to GitHub with random state.
        login_res = await ac.get(
            "/api/auth/github/login?redirect=/review?sample=auth-sql-injection"
        )
        assert login_res.status_code == 302
        location = login_res.headers["location"]
        parsed = urlsplit(location)
        assert parsed.netloc == "github.com"
        state = parse_qs(parsed.query)["state"][0]

        # 2. Callback exchanges code, encrypts token at rest, sets HttpOnly cookie.
        cb_res = await ac.get(f"/api/auth/github/callback?code=tempcode&state={state}")
        assert cb_res.status_code == 302
        assert cb_res.headers["location"] == (
            "http://localhost:3000/review?sample=auth-sql-injection"
        )
        assert "httponly" in cb_res.headers["set-cookie"].lower()
        session_cookie = cb_res.cookies.get(settings.session_cookie_name)
        assert session_cookie is not None

        # Verify raw token is NOT stored in plaintext inside the database.
        async with db.session_factory() as db_sess:
            row = (await db_sess.execute(select(UserSession))).scalar_one()
            assert "ghu_initial_secret" not in row.enc_access_token
            assert "ghr_initial_secret" not in (row.enc_refresh_token or "")
            # Force access token expiry to test automatic transparent refresh.
            row.token_expires_at = datetime.now(UTC) - timedelta(minutes=5)
            await db_sess.commit()

        # 3. Replaying the same OAuth state fails immediately.
        replay_res = await ac.get(f"/api/auth/github/callback?code=tempcode&state={state}")
        assert replay_res.status_code == 400
        assert json.loads(replay_res.text)["error"]["code"] == "AUTH_INVALID_STATE"

        # 4. /api/auth/status refreshes the expired token transparently and returns user + CSRF.
        ac.cookies.set(settings.session_cookie_name, session_cookie)
        status_res = await ac.get("/api/auth/status")
        assert status_res.status_code == 200
        status_body = status_res.json()
        assert status_body["enabled"] is True
        assert status_body["authenticated"] is True
        assert status_body["user"]["login"] == "atulya-dev"
        assert refresh_calls == 1
        csrf = status_body["csrf_token"]

        # 5. Logout rejects missing/wrong CSRF token, succeeds with valid CSRF token.
        bad_logout = await ac.post("/api/auth/logout", headers={"X-CSRF-Token": "wrong"})
        assert bad_logout.status_code == 403

        ok_logout = await ac.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
        assert ok_logout.status_code == 204

        after_status = await ac.get("/api/auth/status")
        assert after_status.json()["authenticated"] is False

    await db.dispose()
