import asyncio
import uuid
from datetime import UTC, datetime, time, timedelta
from types import SimpleNamespace

import pytest
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app import models as m
from app.agent import skills
from app.db import sessionmaker
from app.services import booking
from tests import factories as f


async def test_hold_takes_a_place_and_confirm_books_it(session: AsyncSession) -> None:
    ws = await f.workspace(session)
    user = await f.customer(session, ws)
    pkg = await f.package(session, ws)
    slot = await f.slot(session, ws, capacity=2)
    hold = await booking.hold_slot(session, slot_id=slot.id, end_user_id=user.id, package_id=pkg.id)
    await session.refresh(slot)
    assert slot.booked_count == 1
    with pytest.raises(booking.BookingError, match="details"):
        await booking.confirm_hold(session, hold)
    hold.details_confirmed = True
    appt = await booking.confirm_hold(session, hold)
    await session.refresh(slot)
    assert slot.booked_count == 1  # confirming does not take a second place
    assert appt.status == m.AppointmentStatus.confirmed
    assert hold.status == m.HoldStatus.converted
    follow_ups = (await session.exec(select(m.FollowUp))).all()
    assert {x.type for x in follow_ups} >= {
        m.FollowUpType.prep_reminder,
        m.FollowUpType.results_ready,
    }
    # Confirming twice returns the same appointment.
    assert (await booking.confirm_hold(session, hold)).id == appt.id


async def test_expired_hold_gives_the_place_back(session: AsyncSession) -> None:
    ws = await f.workspace(session)
    user = await f.customer(session, ws)
    slot = await f.slot(session, ws, capacity=1)
    hold = await booking.hold_slot(session, slot_id=slot.id, end_user_id=user.id, package_id=None)
    hold.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.flush()
    with pytest.raises(booking.BookingError, match="expired"):
        await booking.confirm_hold(session, hold)
    await session.refresh(slot)
    assert slot.booked_count == 0
    other = await f.customer(session, ws)
    await booking.hold_slot(session, slot_id=slot.id, end_user_id=other.id, package_id=None)


async def test_new_hold_releases_the_customers_previous_hold(session: AsyncSession) -> None:
    ws = await f.workspace(session)
    user = await f.customer(session, ws)
    a = await f.slot(session, ws, in_days=3)
    b = await f.slot(session, ws, in_days=4)
    first = await booking.hold_slot(session, slot_id=a.id, end_user_id=user.id, package_id=None)
    await booking.hold_slot(session, slot_id=b.id, end_user_id=user.id, package_id=None)
    await session.refresh(a)
    assert first.status == m.HoldStatus.released and a.booked_count == 0


async def test_cancel_and_reschedule_move_capacity(session: AsyncSession) -> None:
    ws = await f.workspace(session)
    user = await f.customer(session, ws)
    a = await f.slot(session, ws, in_days=3)
    b = await f.slot(session, ws, in_days=5)
    appt = await booking.book_directly(session, slot_id=a.id, end_user_id=user.id, package_id=None)
    await booking.reschedule(session, appt, b.id)
    await session.refresh(a)
    await session.refresh(b)
    assert (a.booked_count, b.booked_count, appt.status) == (0, 1, m.AppointmentStatus.rescheduled)
    await booking.set_status(session, appt, m.AppointmentStatus.cancelled)
    await session.refresh(b)
    assert b.booked_count == 0


async def test_last_place_race_has_exactly_one_winner(db: None) -> None:
    """Ten customers try to hold the last place at once, each in its own transaction."""
    make = sessionmaker()
    async with make() as s:
        ws = await f.workspace(s)
        slot = await f.slot(s, ws, capacity=1)
        users = [await f.customer(s, ws) for _ in range(10)]
        await s.commit()
        slot_id, user_ids = slot.id, [u.id for u in users]

    async def attempt(user_id: uuid.UUID) -> bool:
        async with make() as s:
            try:
                await booking.hold_slot(s, slot_id=slot_id, end_user_id=user_id, package_id=None)
                await s.commit()
                return True
            except booking.BookingError:
                await s.rollback()
                return False

    results = await asyncio.gather(*(attempt(u) for u in user_ids))
    assert sum(results) == 1
    async with make() as s:
        slot = await s.get(m.Slot, slot_id)
        assert slot is not None and slot.booked_count == 1
        holds = (await s.exec(select(m.SlotHold))).all()
        assert len(holds) == 1


async def test_generate_slots_follows_schedule_and_is_idempotent(session: AsyncSession) -> None:
    ws = await f.workspace(session)
    clinic = m.Clinic(workspace_id=ws.id, name="Main", timezone="Asia/Singapore")
    session.add(clinic)
    await session.flush()
    doctor = m.Doctor(clinic_id=clinic.id, name="Dr Lee")
    session.add(doctor)
    await session.flush()
    session.add(
        m.Schedule(
            doctor_id=doctor.id, weekday=0, start_time=time(8), end_time=time(10),
            slot_minutes=30, capacity_per_slot=2,
        )
    )  # fmt: skip
    await session.flush()
    created = await booking.generate_slots(session, 14)
    assert created == 8  # two Mondays x four 30-minute slots
    assert await booking.generate_slots(session, 14) == 0
    first = (await session.exec(select(m.Slot))).first()
    assert first is not None
    local = booking.aware(first.starts_at).astimezone(booking.ZoneInfo("Asia/Singapore"))
    assert local.weekday() == 0 and local.hour in (8, 9)


async def test_create_appointment_tool_requires_explicit_confirmation(
    session: AsyncSession,
) -> None:
    ws = await f.workspace(session)
    user = await f.customer(session, ws)
    convo = await f.conversation(session, ws, user)
    slot = await f.slot(session, ws)
    hold = await booking.hold_slot(session, slot_id=slot.id, end_user_id=user.id, package_id=None)
    deps = SimpleNamespace(
        session=session, end_user=user, conversation=convo, user_confirmed=False, cards=[],
        card=lambda kind, **data: deps.cards.append({"type": kind, **data}),
    )  # fmt: skip
    ctx = SimpleNamespace(deps=deps)
    refused = await skills.create_appointment(ctx, str(hold.id))  # type: ignore[arg-type]
    assert refused.startswith("Not done") and hold.status == m.HoldStatus.active
    hold.details_confirmed = True
    deps.user_confirmed = True
    done = await skills.create_appointment(ctx, str(hold.id))  # type: ignore[arg-type]
    assert done.startswith("Booked") and hold.status == m.HoldStatus.converted
    assert deps.cards[-1]["type"] == "booked"
