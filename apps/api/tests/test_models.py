"""Smoke test: every table can be created and the core rows round-trip.

Runs on in-memory SQLite so it needs no Postgres; Postgres-only features (pgvector search,
native enums) are covered by the Alembic migration and future integration tests."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app import models as m


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as s:
        yield s
    await engine.dispose()


def test_all_tables_registered() -> None:
    expected = {
        "workspace", "accounts", "agent_config", "end_users", "conversations", "messages",
        "kb_documents", "kb_chunks", "usage_events", "packages", "add_ons", "clinics",
        "doctors", "schedules", "slots", "appointments",
    }  # fmt: skip
    assert expected <= set(SQLModel.metadata.tables)


async def test_core_rows_round_trip(session: AsyncSession) -> None:
    ws = m.Workspace(name="Demo Clinic", timezone="Asia/Singapore")
    session.add(ws)
    await session.flush()

    session.add(
        m.Account(
            workspace_id=ws.id, email="owner@example.com", full_name="Owner",
            password_hash="x", role=m.AccountRole.owner,
        )
    )  # fmt: skip
    session.add(
        m.AgentConfig(
            workspace_id=ws.id, primary_model="openai/gpt-4o-mini",
            fallback_models=["anthropic/claude-haiku"], monthly_token_budget=1_000_000,
        )
    )  # fmt: skip
    user = m.EndUser(workspace_id=ws.id, name="Customer", locale="en")
    session.add(user)
    await session.flush()

    convo = m.Conversation(workspace_id=ws.id, end_user_id=user.id)
    session.add(convo)
    await session.flush()
    session.add(
        m.Message(
            conversation_id=convo.id, role=m.MessageRole.assistant, text="Hello!",
            sources=[{"doc": "faq"}], model="openai/gpt-4o-mini",
            prompt_tokens=10, completion_tokens=3, latency_ms=120,
        )
    )  # fmt: skip

    pkg = m.Package(workspace_id=ws.id, name="Basic Screening", price=Decimal("188.00"))
    clinic = m.Clinic(workspace_id=ws.id, name="Main Clinic")
    session.add_all([pkg, clinic])
    await session.flush()
    doctor = m.Doctor(clinic_id=clinic.id, name="Dr Tan", languages=["en", "zh"])
    session.add(doctor)
    await session.flush()
    session.add(m.Schedule(doctor_id=doctor.id, weekday=0, start_time=time(9), end_time=time(12)))
    start = datetime(2027, 1, 4, 1, 0, tzinfo=UTC)
    slot = m.Slot(
        doctor_id=doctor.id, starts_at=start, ends_at=start + timedelta(minutes=30),
        capacity=2, booked_count=1,
    )  # fmt: skip
    session.add(slot)
    await session.flush()
    session.add(
        m.Appointment(
            slot_id=slot.id, end_user_id=user.id, package_id=pkg.id,
            status=m.AppointmentStatus.no_show,
        )
    )  # fmt: skip
    await session.commit()

    appt = (await session.exec(select(m.Appointment))).one()
    assert appt.status is m.AppointmentStatus.no_show
    msg = (await session.exec(select(m.Message))).one()
    assert msg.sources == [{"doc": "faq"}]
    config = (await session.exec(select(m.AgentConfig))).one()
    assert config.fallback_models == ["anthropic/claude-haiku"]


def test_initial_migration_creates_every_table() -> None:
    import re
    from pathlib import Path

    migrations = Path(__file__).resolve().parents[1] / "alembic" / "versions"
    source = "\n".join(p.read_text(encoding="utf-8") for p in migrations.glob("*.py"))
    created = set(re.findall(r"op\.create_table\(\s*['\"](\w+)['\"]", source))
    assert created == set(SQLModel.metadata.tables)


def test_migrations_run_up_and_down(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Alembic upgrade -> downgrade -> upgrade on SQLite, then the schema matches the models."""
    from pathlib import Path

    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    from alembic import command
    from app.config import get_settings

    db = (tmp_path / "migrate.db").as_posix()
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db}")
    get_settings.cache_clear()
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    inspector = inspect(create_engine(f"sqlite:///{db}"))
    tables = set(inspector.get_table_names()) - {"alembic_version"}
    assert tables == set(SQLModel.metadata.tables)
    for name, table in SQLModel.metadata.tables.items():
        columns = {c["name"] for c in inspector.get_columns(name)}
        assert columns == {c.name for c in table.columns}, name
