"""GitHub App OAuth login, callback, session status, and logout routes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select

from app.api.deps_auth import (
    _ensure_utc,
    effective_cookie_secure,
    resolve_optional_session,
    safe_redirect_path,
    verify_csrf,
)
from app.config import Settings
from app.db.models import OAuthState, User, UserSession
from app.db.session import DatabaseManager
from app.observability.errors import ErrorCode, PRLensError
from app.observability.logging import get_logger
from app.schemas.auth import AuthStatusResponse
from app.services.crypto import TokenCipher, generate_opaque_token, hash_token
from app.services.github_app import GitHubAppClient

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = get_logger(__name__)

_OAUTH_STATE_TTL = timedelta(minutes=10)


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        domain=settings.session_cookie_domain,
        secure=effective_cookie_secure(settings),
        httponly=True,
        samesite=settings.session_cookie_samesite,
    )


@router.get("/status", response_model=AuthStatusResponse)
async def auth_status(request: Request) -> AuthStatusResponse:
    """Return authentication status and CSRF token (never fails when auth is disabled)."""
    settings: Settings = request.app.state.settings
    if not settings.is_github_auth_configured:
        return AuthStatusResponse(
            enabled=False,
            authenticated=False,
            app_install_url=settings.github_app_install_url,
        )

    session = await resolve_optional_session(request)
    if session is None:
        return AuthStatusResponse(
            enabled=True,
            authenticated=False,
            app_install_url=settings.github_app_install_url,
        )

    return AuthStatusResponse(
        enabled=True,
        authenticated=True,
        user=session.user,
        csrf_token=session.csrf_token,
        app_install_url=settings.github_app_install_url,
    )


@router.get("/github/login")
async def github_login(
    request: Request,
    redirect: str = Query(default="/"),
) -> RedirectResponse:
    """Start GitHub App user authorization with a single-use DB-backed CSRF state."""
    state = request.app.state
    settings: Settings = state.settings
    db: DatabaseManager | None = state.db
    github_app: GitHubAppClient | None = state.github_app

    if not settings.is_github_auth_configured or db is None or github_app is None:
        raise PRLensError(ErrorCode.AUTH_NOT_CONFIGURED)

    safe_target = safe_redirect_path(redirect)
    raw_state = generate_opaque_token(24)
    state_hash = hash_token(raw_state)
    now = datetime.now(UTC)

    async with db.session_factory() as db_session:
        # opportunistically prune expired OAuth states
        await db_session.execute(delete(OAuthState).where(OAuthState.expires_at <= now))
        db_session.add(
            OAuthState(
                state_hash=state_hash,
                redirect_path=safe_target,
                expires_at=now + _OAUTH_STATE_TTL,
            )
        )
        await db_session.commit()

    redirect_uri = settings.github_oauth_redirect_uri or str(
        request.url_for("github_callback")
    )
    authorize_url = github_app.build_authorize_url(state=raw_state, redirect_uri=redirect_uri)
    return RedirectResponse(url=authorize_url, status_code=302)


@router.get("/github/callback", name="github_callback")
async def github_callback(
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
) -> RedirectResponse:
    """Complete GitHub OAuth code exchange, encrypt tokens, and issue HttpOnly session cookie."""
    app_state = request.app.state
    settings: Settings = app_state.settings
    db: DatabaseManager | None = app_state.db
    cipher: TokenCipher | None = app_state.token_cipher
    github_app: GitHubAppClient | None = app_state.github_app

    if (
        not settings.is_github_auth_configured
        or db is None
        or cipher is None
        or github_app is None
    ):
        raise PRLensError(ErrorCode.AUTH_NOT_CONFIGURED)

    if not code or not state:
        raise PRLensError(ErrorCode.AUTH_INVALID_STATE)

    now = datetime.now(UTC)
    state_hash = hash_token(state)

    async with db.session_factory() as db_session:
        stored_state = (
            await db_session.execute(
                select(OAuthState).where(OAuthState.state_hash == state_hash)
            )
        ).scalar_one_or_none()
        if stored_state is None:
            raise PRLensError(ErrorCode.AUTH_INVALID_STATE)

        redirect_path = safe_redirect_path(stored_state.redirect_path)
        is_expired = _ensure_utc(stored_state.expires_at) <= now
        # Consume state immediately so replays fail even if token exchange fails.
        await db_session.delete(stored_state)
        await db_session.commit()

        if is_expired:
            raise PRLensError(ErrorCode.AUTH_INVALID_STATE)

    redirect_uri = settings.github_oauth_redirect_uri or str(
        request.url_for("github_callback")
    )
    bundle = await github_app.exchange_code_for_tokens(code=code, redirect_uri=redirect_uri)
    profile = await github_app.fetch_authenticated_user(bundle.access_token)

    raw_session_id = generate_opaque_token(32)
    session_hash = hash_token(raw_session_id)
    csrf_token = generate_opaque_token(24)

    async with db.session_factory() as db_session:
        user = (
            await db_session.execute(
                select(User).where(User.github_user_id == profile.github_user_id)
            )
        ).scalar_one_or_none()
        if user is None:
            user = User(
                github_user_id=profile.github_user_id,
                login=profile.login,
                name=profile.name,
                avatar_url=profile.avatar_url,
                email=profile.email,
            )
            db_session.add(user)
            await db_session.flush()
        else:
            user.login = profile.login
            user.name = profile.name
            user.avatar_url = profile.avatar_url
            user.email = profile.email

        db_session.add(
            UserSession(
                id_hash=session_hash,
                user_id=user.id,
                csrf_token=csrf_token,
                enc_access_token=cipher.encrypt(bundle.access_token),
                enc_refresh_token=(
                    cipher.encrypt(bundle.refresh_token) if bundle.refresh_token else None
                ),
                token_expires_at=bundle.expires_at,
                refresh_token_expires_at=bundle.refresh_expires_at,
                expires_at=now + timedelta(seconds=settings.session_ttl_seconds),
            )
        )
        await db_session.commit()

    logger.info("auth.login.completed", github_login=profile.login)
    frontend_target = f"{settings.frontend_base_url.rstrip('/')}{redirect_path}"
    response = RedirectResponse(url=frontend_target, status_code=302)
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_id,
        max_age=settings.session_ttl_seconds,
        path="/",
        domain=settings.session_cookie_domain,
        secure=effective_cookie_secure(settings),
        httponly=True,
        samesite=settings.session_cookie_samesite,
    )
    return response


@router.post("/logout")
async def logout(request: Request) -> Response:
    """Revoke the active server-side session (CSRF-protected) and clear the cookie."""
    app_state = request.app.state
    settings: Settings = app_state.settings
    db: DatabaseManager | None = app_state.db

    session = await resolve_optional_session(request)
    if session is not None:
        verify_csrf(request, session)
        if db is not None:
            async with db.session_factory() as db_session:
                await db_session.execute(
                    delete(UserSession).where(UserSession.id_hash == session.session_id_hash)
                )
                await db_session.commit()
        logger.info("auth.logout.completed", github_login=session.user.login)

    response = Response(status_code=204)
    _clear_session_cookie(response, settings)
    return response
