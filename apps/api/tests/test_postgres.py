"""Postgres-only behaviour (pgvector search, row locking under real concurrency).
Skipped unless TEST_POSTGRES_URL points at an empty database with pgvector available, e.g.
postgresql+asyncpg://agent:agent@localhost:5432/agent_test (docker compose up postgres)."""

import asyncio
import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app import models as m
from app.agent.embeddings import HashEmbedder
from app.services import booking, kb
from tests import factories as f

pytestmark = pytest.mark.postgres


@pytest.fixture
async def pg() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(os.environ["TEST_POSTGRES_URL"])
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(SQLModel.metadata.drop_all)
        await conn.run_sync(SQLModel.metadata.create_all)
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)
    await engine.dispose()


async def test_pgvector_search_ranks_the_matching_chunk_first(
    pg: async_sessionmaker[AsyncSession],
) -> None:
    embedder = HashEmbedder(1536)
    async with pg() as s:
        ws = await f.workspace(s)
        for title, body in [("Fasting", "Fast for ten hours"), ("Parking", "Basement car park")]:
            doc = m.KbDocument(workspace_id=ws.id, title=title)
            s.add(doc)
            await s.flush()
            await kb.ingest_text(s, embedder, doc, body, 1200)
        await s.commit()
        query = (await embedder.embed(["where is the car park"]))[0][0]
        found = await kb.search(s, ws.id, query, 2)
        assert found[0].title == "Parking"


async def test_capacity_race_on_postgres(pg: async_sessionmaker[AsyncSession]) -> None:
    async with pg() as s:
        ws = await f.workspace(s)
        slot = await f.slot(s, ws, capacity=2)
        users = [await f.customer(s, ws) for _ in range(20)]
        await s.commit()

    async def attempt(user_id: object) -> bool:
        async with pg() as s:
            try:
                await booking.hold_slot(s, slot_id=slot.id, end_user_id=user_id, package_id=None)  # type: ignore[arg-type]
                await s.commit()
                return True
            except booking.BookingError:
                return False

    assert sum(await asyncio.gather(*(attempt(u.id) for u in users))) == 2
