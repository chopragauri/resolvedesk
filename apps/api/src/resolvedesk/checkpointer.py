"""LangGraph Postgres checkpointer.

AsyncPostgresSaver.from_conn_string hardcodes prepare_threshold=0, which breaks
Supavisor transaction mode. The pool is built here so CHECKPOINT_PREPARE_THRESHOLD
can be `none` on a pooler and `0` on a direct local connection.
"""

from __future__ import annotations

from typing import Any, cast

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from resolvedesk.config import get_settings


async def open_checkpointer() -> tuple[AsyncConnectionPool, AsyncPostgresSaver]:
    settings = get_settings()
    pool = AsyncConnectionPool(
        conninfo=settings.checkpoint_database_url,
        min_size=1,
        max_size=4,
        open=False,
        kwargs={
            "autocommit": True,
            "prepare_threshold": settings.prepare_threshold(),
            "row_factory": dict_row,
        },
    )
    await pool.open()
    saver = AsyncPostgresSaver(cast(Any, pool))
    await saver.setup()
    return pool, saver


async def close_checkpointer(pool: Any) -> None:
    await pool.close()
