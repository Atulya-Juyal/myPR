"""Unit and integration tests for Milestone G2 Option B (Publish Review to GitHub)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
from app.config import Settings
from app.db.models import User, UserSession
from app.db.session import DatabaseManager
from app.main import create_app
from app.schemas.publish import PublishFindingInput
from app.services.crypto import TokenCipher, hash_token
from app.services.github_writer import (
    GitHubReviewWriter,
    build_inline_comment_payload,
    build_review_body,
    format_inline_comment_body,
)


def _sample_finding(
    *,
    fid: str = "f-1",
    line_start: int | None = 12,
    line_end: int | None = 12,
    patch: str | None = 'row = conn.execute("SELECT * FROM users WHERE email = ?", (email,))',
    is_file_level: bool = False,
) -> PublishFindingInput:
    return PublishFindingInput(
        id=fid,
        file_path="app/auth/login.py",
        line_start=line_start,
        line_end=line_end,
        side="RIGHT",
        severity="critical",
        category="security",
        title="SQL injection via f-string",
        explanation="Use parameterized queries instead of interpolating untrusted input.",
        suggested_patch=patch,
        is_file_level=is_file_level,
    )


def test_format_inline_comment_and_fence_escaping():
    f_std = _sample_finding()
    body = format_inline_comment_body(f_std)
    assert "**[CRITICAL · SECURITY] SQL injection via f-string**" in body
    assert "```suggestion\nrow = conn.execute(" in body

    f_nested = _sample_finding(patch="```python\nprint(1)\n```")
    nested_body = format_inline_comment_body(f_nested)
    assert "```suggestion" not in nested_body
    assert "````\n```python" in nested_body


def test_build_inline_comment_payload_single_and_multiline():
    single = build_inline_comment_payload(_sample_finding(line_start=12, line_end=12))
    assert single["line"] == 12
    assert "start_line" not in single

    multi = build_inline_comment_payload(_sample_finding(line_start=12, line_end=15))
    assert multi["start_line"] == 12
    assert multi["start_side"] == "RIGHT"
    assert multi["line"] == 15
    assert multi["side"] == "RIGHT"


def test_build_review_body_includes_marker_and_unanchored_findings():
    body = build_review_body(
        summary="Found one file-level issue.",
        risk_score=74,
        summary_findings=[_sample_finding(line_start=None, line_end=None, is_file_level=True)],
    )
    assert body.startswith("<!-- mypr:review -->")
    assert "**Risk Score:** `74/100`" in body
    assert "File-level & additional findings" in body
    assert "`app/auth/login.py`" in body


async def _seed_auth_app(tmp_path, handler):
    db_file = tmp_path / "publish_test.sqlite"
    db = DatabaseManager(f"sqlite+aiosqlite:///{db_file}")
    await db.create_tables()

    secret = "test-publish-secret"
    cipher = TokenCipher(secret)
    raw_session = "opaque-publish-session"
    csrf = "csrf-publish-xyz"

    async with db.session_factory() as db_sess:
        user = User(github_user_id=77, login="reviewer-dev", name="Reviewer")
        db_sess.add(user)
        await db_sess.flush()
        db_sess.add(
            UserSession(
                id_hash=hash_token(raw_session),
                user_id=user.id,
                csrf_token=csrf,
                enc_access_token=cipher.encrypt("ghu_publish_token"),
                expires_at=datetime.now(UTC) + timedelta(hours=2),
            )
        )
        await db_sess.commit()

    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file}",
        session_secret_key=secret,
        github_app_client_id="Iv1.testclient",
        github_app_client_secret="test-secret",
        github_app_slug="mypr-app",
    )
    writer = GitHubReviewWriter(transport=httpx.MockTransport(handler))
    app = create_app(settings, github_writer=writer, db_manager=db)
    return app, db, settings, raw_session, csrf


async def test_publish_review_auth_csrf_and_happy_path(tmp_path):
    captured_posts: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == "Bearer ghu_publish_token"
        if request.method == "GET" and request.url.path == "/repos/octo/demo/pulls/5":
            return httpx.Response(
                200,
                json={"head": {"sha": "abc1234"}, "user": {"login": "teammate"}},
            )
        if request.method == "POST" and request.url.path == "/repos/octo/demo/pulls/5/reviews":
            captured_posts.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(
                200,
                json={
                    "id": 9001,
                    "html_url": "https://github.com/octo/demo/pull/5#pullrequestreview-9001",
                },
            )
        return httpx.Response(404)

    app, db, settings, raw_session, csrf = await _seed_auth_app(tmp_path, handler)
    body = {
        "repo": "octo/demo",
        "pull_number": 5,
        "commit_id": "abc1234",
        "event": "REQUEST_CHANGES",
        "summary": "Critical SQLi needs fixing.",
        "risk_score": 92,
        "findings": [
            _sample_finding(fid="f-inline").model_dump(),
            _sample_finding(
                fid="f-file",
                line_start=None,
                line_end=None,
                is_file_level=True,
            ).model_dump(),
        ],
    }

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        assert (await ac.post("/api/github/reviews/publish", json=body)).status_code == 401

        ac.cookies.set(settings.session_cookie_name, raw_session)
        assert (
            await ac.post(
                "/api/github/reviews/publish",
                json=body,
                headers={"X-CSRF-Token": "wrong"},
            )
        ).status_code == 403

        bad_repo = {**body, "repo": "not-valid-repo"}
        assert (
            await ac.post(
                "/api/github/reviews/publish",
                json=bad_repo,
                headers={"X-CSRF-Token": csrf},
            )
        ).status_code == 422

        ok_res = await ac.post(
            "/api/github/reviews/publish",
            json=body,
            headers={"X-CSRF-Token": csrf},
        )
        assert ok_res.status_code == 200
        data = ok_res.json()
        assert data["review_id"] == 9001
        assert data["event_posted"] == "REQUEST_CHANGES"
        assert data["verdict_downgraded"] is False
        assert data["inline_comments_posted"] == 1
        assert data["fallback_comments_count"] == 0

    assert len(captured_posts) == 1
    assert len(captured_posts[0]["comments"]) == 1
    assert "```suggestion" in captured_posts[0]["comments"][0]["body"]
    assert "File-level & additional findings" in captured_posts[0]["body"]
    await db.dispose()


async def test_publish_review_downgrades_own_pr_and_handles_422_stale_anchor(tmp_path):
    attempts: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/repos/octo/demo/pulls/8":
            return httpx.Response(
                200,
                json={"head": {"sha": "newhead999"}, "user": {"login": "reviewer-dev"}},
            )
        if request.method == "POST" and request.url.path == "/repos/octo/demo/pulls/8/reviews":
            payload = json.loads(request.content.decode("utf-8"))
            attempts.append(payload)
            if len(attempts) == 1:
                return httpx.Response(
                    422,
                    json={
                        "message": "Unprocessable Entity",
                        "errors": ["line could not be resolved"],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "id": 9002,
                    "html_url": "https://github.com/octo/demo/pull/8#pullrequestreview-9002",
                },
            )
        return httpx.Response(404)

    app, db, settings, raw_session, csrf = await _seed_auth_app(tmp_path, handler)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        ac.cookies.set(settings.session_cookie_name, raw_session)
        res = await ac.post(
            "/api/github/reviews/publish",
            headers={"X-CSRF-Token": csrf},
            json={
                "repo": "octo/demo",
                "pull_number": 8,
                "commit_id": "oldhead111",
                "event": "APPROVE",
                "summary": "Looks good overall.",
                "risk_score": 15,
                "findings": [_sample_finding(fid="f-stale").model_dump()],
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["event_posted"] == "COMMENT"
        assert data["verdict_downgraded"] is True
        assert data["inline_comments_posted"] == 0
        assert data["fallback_comments_count"] == 1
        assert data["commit_id"] == "newhead999"

    assert len(attempts) == 2
    assert attempts[0]["event"] == "COMMENT"
    assert "comments" in attempts[0]
    assert "comments" not in attempts[1]
    assert attempts[1]["commit_id"] == "newhead999"
    assert "SQL injection via f-string" in attempts[1]["body"]
    await db.dispose()
