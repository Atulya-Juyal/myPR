"""Async SQLAlchemy engine and session factory."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.db.models import Base


def normalize_database_url(url: str) -> str:
    """Normalize standard Postgres URLs (Neon/Supabase/Render) for asyncpg."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+asyncpg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+asyncpg://" + cleaned[len("postgresql://") :]
    return cleaned


class DatabaseManager:
    """Manages async database engine lifecycle and scoped sessions."""

    def __init__(self, database_url: str, *, echo: bool = False) -> None:
        normalized = normalize_database_url(database_url)
        engine_kwargs: dict[str, object] = {"echo": echo}
        if not normalized.startswith("sqlite"):
            engine_kwargs["pool_pre_ping"] = True
            engine_kwargs["pool_size"] = 5
            engine_kwargs["max_overflow"] = 5
        self.engine: AsyncEngine = create_async_engine(normalized, **engine_kwargs)
        self.session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )

    async def create_tables(self) -> None:
        """Create missing tables (used for isolated SQLite tests and quick local bootstrap)."""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def dispose(self) -> None:
        """Gracefully close pooled database connections."""
        await self.engine.dispose()
