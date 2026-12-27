"""Async database engine/session management and the health probe."""

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def create_engine(database_url: str) -> AsyncEngine:
    # Creating the engine does not open a connection; that happens on first use.
    return create_async_engine(database_url, pool_pre_ping=True, pool_size=5, max_overflow=5)


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


async def check_database(engine: AsyncEngine) -> dict[str, str | None]:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
        timescale = await conn.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname = 'timescaledb'")
        )
        revision = None
        has_alembic = await conn.scalar(text("SELECT to_regclass('public.alembic_version')"))
        if has_alembic:
            revision = await conn.scalar(text("SELECT version_num FROM alembic_version"))
    return {"timescaledb": timescale, "migration_revision": revision}
