"""Small builders for test data."""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from sqlmodel.ext.asyncio.session import AsyncSession

from app import models as m


async def workspace(session: AsyncSession, **config: object) -> m.Workspace:
    ws = m.Workspace(name="Prominence Hospital", timezone="Asia/Singapore")
    session.add(ws)
    await session.flush()
    session.add(
        m.AgentConfig(
            workspace_id=ws.id,
            bot_name="Jane Doe",
            primary_model="primary/model",
            fallback_models=["fallback/model"],
            **config,
        )
    )
    await session.flush()
    return ws


async def customer(session: AsyncSession, ws: m.Workspace, **kw: object) -> m.EndUser:
    user = m.EndUser(workspace_id=ws.id, **kw)
    session.add(user)
    await session.flush()
    return user


async def conversation(session: AsyncSession, ws: m.Workspace, user: m.EndUser) -> m.Conversation:
    convo = m.Conversation(workspace_id=ws.id, end_user_id=user.id)
    session.add(convo)
    await session.flush()
    return convo


async def package(session: AsyncSession, ws: m.Workspace) -> m.Package:
    pkg = m.Package(
        workspace_id=ws.id,
        name="Essential Health Screening",
        price=Decimal("188.00"),
        preparation="Fast for 10 hours.",
    )
    session.add(pkg)
    await session.flush()
    return pkg


async def slot(
    session: AsyncSession, ws: m.Workspace, capacity: int = 1, in_days: int = 3
) -> m.Slot:
    clinic = m.Clinic(workspace_id=ws.id, name="Main", timezone="Asia/Singapore")
    session.add(clinic)
    await session.flush()
    doctor = m.Doctor(clinic_id=clinic.id, name="Dr Tan", languages=["en", "zh"])
    session.add(doctor)
    await session.flush()
    start = datetime.combine(datetime.now(UTC).date() + timedelta(days=in_days), time(1), UTC)
    s = m.Slot(
        doctor_id=doctor.id,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        capacity=capacity,
    )
    session.add(s)
    await session.flush()
    return s
