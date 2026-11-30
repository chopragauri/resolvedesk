from __future__ import annotations

import os

import httpx
import pytest
from httpx import ASGITransport
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

from resolvedesk.config import get_settings
from resolvedesk.db import dispose_engine
from resolvedesk.main import create_app
from resolvedesk.models import Base


@pytest.fixture(autouse=True)
async def _reset_engine() -> None:
    await dispose_engine()
    get_settings.cache_clear()
    yield
    await dispose_engine()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_health() -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body == {"status": "ok", "database": "ok"}


@pytest.mark.asyncio
async def test_migration_creates_model_tables() -> None:
    engine = create_async_engine(os.environ["DATABASE_URL"])
    async with engine.connect() as connection:
        table_names = set(await connection.run_sync(lambda sync: inspect(sync).get_table_names()))
    await engine.dispose()
    assert set(Base.metadata.tables) <= table_names
    assert "alembic_version" in table_names


def test_openapi_names_the_message_response() -> None:
    schema = create_app().openapi()
    fields = schema["components"]["schemas"]["MessageOut"]["properties"]
    assert {"ticket_id", "run_id", "status", "reply"} <= set(fields)


def test_dev_login_is_disabled_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DEV_AUTH_ENABLED", "true")
    get_settings.cache_clear()
    try:
        assert get_settings().dev_login_allowed() is False
    finally:
        get_settings.cache_clear()
