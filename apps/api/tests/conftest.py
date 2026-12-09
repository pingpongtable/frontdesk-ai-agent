"""Shared fixtures. Every test gets a fresh SQLite database and offline models, so the suite
needs no Postgres, Redis or API key. Postgres-only tests are marked ``postgres`` and skip
unless TEST_POSTGRES_URL is set."""

import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

import app.models  # noqa: F401
from app.config import get_settings
from app.db import dispose_engine, get_engine, sessionmaker


@pytest.fixture(autouse=True)
def _env(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    if request.node.get_closest_marker("seed"):
        yield  # the seed suite configures its own (session-wide) server
        return
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setenv("MODEL_MODE", "offline")
    monkeypatch.setenv("UPLOAD_DIR", (tmp_path / "uploads").as_posix())
    monkeypatch.setenv("JWT_SECRET", "test-secret-not-for-production-use-0123456789")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
async def db() -> AsyncIterator[None]:
    async with get_engine().begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    yield
    await dispose_engine()


@pytest.fixture
async def session(db: None) -> AsyncIterator[AsyncSession]:
    async with sessionmaker()() as s:
        yield s


@pytest.fixture
async def client(db: None) -> AsyncIterator[AsyncClient]:
    from app.main import create_app

    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        c.app = app  # type: ignore[attr-defined]
        yield c


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("TEST_POSTGRES_URL"):
        return
    skip = pytest.mark.skip(reason="needs Postgres: set TEST_POSTGRES_URL")
    for item in items:
        if "postgres" in item.keywords:
            item.add_marker(skip)
