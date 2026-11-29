"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from resolvedesk import __version__
from resolvedesk.api import install
from resolvedesk.checkpointer import close_checkpointer, open_checkpointer
from resolvedesk.config import get_settings
from resolvedesk.db import dispose_engine, get_engine
from resolvedesk.logging import configure_logging
from resolvedesk.store import seed


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    pool, saver = await open_checkpointer()
    app.state.pool = pool
    app.state.checkpointer = saver
    if settings.seed_on_start and settings.environment != "production":
        await seed()
    try:
        yield
    finally:
        await close_checkpointer(pool)
        await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title="ResolveDesk", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    async def health() -> dict[str, str]:
        async with get_engine().connect() as connection:
            await connection.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}

    install(app)
    return app


app = create_app()
