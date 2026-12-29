"""Session resolution, automatic OAuth token refresh, CSRF check, and redirect guards."""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import Settings
from app.db.models import UserSession
from app.db.session import DatabaseManager
from app.observability.errors import ErrorCode, PRLensError
from app.observability.logging import get_logger
from app.schemas.auth import AuthUser
from app.services.crypto import TokenCipher, hash_token
from app.services.github_app import GitHubAppClient

logger = get_logger(__name__)

_REFRESH_LEEWAY = timedelta(seconds=120)
CSRF_HEADER_NAME = "X-CSRF-Token"


@dataclass(frozen=True, slots=True)
class SessionContext:
    """Resolved, authenticated user session with decrypted GitHub user access token."""

    session_id_hash: str
    user: AuthUser
    csrf_token: str
    access_token: str


def _ensure_utc(dt: datetime) -> datetime:
    """Attach UTC tzinfo when SQLite returns naive timestamps."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def safe_redirect_path(raw_path: str | None) -> str:
    """Allow strictly relative paths starting with `/` to prevent open redirects."""
    if not raw_path:
        return "/"
    cleaned = raw_path.strip()
    if not cleaned.startswith("/") or cleaned.startswith("//") or "\\" in cleaned:
        return "/"
    parsed = urlsplit(cleaned)
    if parsed.scheme or parsed.netloc:
        return "/"
    return cleaned


def effective_cookie_secure(settings: Settings) -> bool:
    """Enforce `Secure` whenever `SameSite=None` (required by modern browsers)."""
    return settings.session_cookie_secure or settings.session_cookie_samesite == "none"


async def resolve_optional_session(request: Request) -> SessionContext | None:
    """Resolve the active cookie session, refreshing expired GitHub tokens transparently.

    Returns `None` for anonymous visitors or when auth/DB is not configured.
    """
    state = request.app.state
    settings: Settings = state.settings
    db: DatabaseManager | None = state.db
    cipher: TokenCipher | None = state.token_cipher
    github_app: GitHubAppClient | None = state.github_app

    if db is None or cipher is None or github_app is None:
        return None

    raw_cookie = request.cookies.get(settings.session_cookie_name)
    if not raw_cookie:
        return None

    id_hash = hash_token(raw_cookie)
    now = datetime.now(UTC)

    async with db.session_factory() as db_session:
        stmt = (
            select(UserSession)
            .options(selectinload(UserSession.user))
            .where(UserSession.id_hash == id_hash)
        )
        record = (await db_session.execute(stmt)).scalar_one_or_none()
        if record is None:
            return None

        if _ensure_utc(record.expires_at) <= now:
            await db_session.delete(record)
            await db_session.commit()
            return None

        try:
            access_token = cipher.decrypt(record.enc_access_token)
            refresh_token = (
                cipher.decrypt(record.enc_refresh_token) if record.enc_refresh_token else None
            )
        except ValueError:
            logger.warning("auth.session.decrypt_failed")
            await db_session.delete(record)
            await db_session.commit()
            return None

        # Proactively refresh expiring GitHub App user access tokens.
        token_exp = _ensure_utc(record.token_expires_at) if record.token_expires_at else None
        if token_exp is not None and token_exp <= now + _REFRESH_LEEWAY and refresh_token:
            try:
                bundle = await github_app.refresh_user_tokens(refresh_token=refresh_token)
                access_token = bundle.access_token
                record.enc_access_token = cipher.encrypt(bundle.access_token)
                if bundle.refresh_token:
                    record.enc_refresh_token = cipher.encrypt(bundle.refresh_token)
                record.token_expires_at = bundle.expires_at
                record.refresh_token_expires_at = bundle.refresh_expires_at
            except PRLensError:
                logger.warning("auth.token.refresh_failed")
                await db_session.delete(record)
                await db_session.commit()
                return None

        record.last_seen_at = now
        user_dto = AuthUser(
            id=record.user.id,
            github_user_id=record.user.github_user_id,
            login=record.user.login,
            name=record.user.name,
            avatar_url=record.user.avatar_url,
        )
        csrf_token = record.csrf_token
        await db_session.commit()

        return SessionContext(
            session_id_hash=id_hash,
            user=user_dto,
            csrf_token=csrf_token,
            access_token=access_token,
        )


async def require_session(request: Request) -> SessionContext:
    """Require an active authenticated GitHub session or raise a typed HTTP error."""
    settings: Settings = request.app.state.settings
    if not settings.is_github_auth_configured:
        raise PRLensError(ErrorCode.AUTH_NOT_CONFIGURED)
    session = await resolve_optional_session(request)
    if session is None:
        raise PRLensError(ErrorCode.AUTH_REQUIRED)
    return session


def verify_csrf(request: Request, session: SessionContext) -> None:
    """Verify `X-CSRF-Token` header using constant-time comparison."""
    presented = request.headers.get(CSRF_HEADER_NAME, "").strip()
    if not presented or not hmac.compare_digest(presented, session.csrf_token):
        raise PRLensError(ErrorCode.CSRF_INVALID)
