"""Async engine and session helpers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from resolvedesk.config import get_settings

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def make_engine(url: str) -> AsyncEngine:
    return create_async_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10)


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = make_engine(get_settings().database_url)
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    global _sessionmaker
    if _sessionmaker is None:
        _sessionmaker = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _sessionmaker


async def dispose_engine() -> None:
    global _engine, _sessionmaker
    engine = _engine
    _engine = None
    _sessionmaker = None
    if engine is None:
        return
    try:
        await engine.dispose()
    except Exception:
        # A test loop may already be closed. Dropping the engine is enough.
        return


@asynccontextmanager
async def session_scope(role: str, customer_id: str) -> AsyncIterator[AsyncSession]:
    """Open a transaction with the actor GUCs that Row Level Security reads."""

    factory = get_sessionmaker()
    async with factory() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.role', :role, true)"),
                {"role": role},
            )
            await session.execute(
                text("SELECT set_config('app.customer_id', :customer_id, true)"),
                {"customer_id": customer_id},
            )
            yield session
