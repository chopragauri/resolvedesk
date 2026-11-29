"""Shared fixtures. Environment is pinned before the app is imported."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parents[3]


def pytest_configure(config: pytest.Config) -> None:
    os.environ.setdefault("ENVIRONMENT", "test")
    os.environ.setdefault(
        "DATABASE_URL",
        "postgresql+asyncpg://resolvedesk_app:resolvedesk_app@localhost:5432/resolvedesk_test",
    )
    os.environ.setdefault(
        "MIGRATE_DATABASE_URL",
        "postgresql+asyncpg://gaurichopra@localhost:5432/resolvedesk_test",
    )
    os.environ.setdefault(
        "CHECKPOINT_DATABASE_URL",
        "postgresql://gaurichopra@localhost:5432/resolvedesk_test",
    )
    os.environ.setdefault("SEED_ON_START", "false")
    os.environ.setdefault("LLM_PROVIDER", "fake")
    os.environ.setdefault("DEV_AUTH_ENABLED", "true")
    del config


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> Iterator[None]:
    config = Config(str(ROOT / "apps" / "api" / "alembic.ini"))
    command.upgrade(config, "head")
    yield


@pytest.fixture(scope="session", autouse=True)
async def _close_engine() -> None:
    yield
    from resolvedesk.db import dispose_engine

    await dispose_engine()
