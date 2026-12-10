"""Slots, holds and appointments.

Capacity is protected by a single conditional UPDATE (``booked_count < capacity``), so two
customers racing for the last place cannot both get it. A hold takes a place immediately;
confirming turns the hold into an appointment; an expired or released hold gives it back.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import update
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import (
    AddOn,
    Appointment,
    AppointmentStatus,
    Clinic,
    Closure,
    Doctor,
    FollowUp,
    FollowUpType,
    HoldStatus,
    Package,
    Schedule,
    Slot,
    SlotHold,
)


class BookingError(Exception):
    """A booking rule was broken; the message is safe to show the customer or the agent."""


def now() -> datetime:
    return datetime.now(UTC)


def aware(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def _take_place(session: AsyncSession, slot_id: uuid.UUID) -> bool:
    result = await session.exec(
        update(Slot)
        .where(col(Slot.id) == slot_id, col(Slot.booked_count) < col(Slot.capacity))
        .values(booked_count=Slot.booked_count + 1)
    )
    return bool(result.rowcount)


async def _give_back(session: AsyncSession, slot_id: uuid.UUID) -> None:
    await session.exec(
        update(Slot)
        .where(col(Slot.id) == slot_id, col(Slot.booked_count) > 0)
        .values(booked_count=Slot.booked_count - 1)
    )


async def expire_holds(session: AsyncSession) -> int:
    expired = (
        await session.exec(
            select(SlotHold).where(
                SlotHold.status == HoldStatus.active, col(SlotHold.expires_at) < now()
            )
        )
    ).all()
    for hold in expired:
        hold.status = HoldStatus.expired
        await _give_back(session, hold.slot_id)
    return len(expired)


async def remove_open_slots(
    session: AsyncSession, closure: Closure, timezone: str
) -> tuple[int, int]:
    """Delete empty slots inside a new closure. Returns (removed, kept because booked)."""
    tz = ZoneInfo(timezone)
    start = datetime.combine(closure.start_date, time(), tz)
    end = datetime.combine(closure.end_date + timedelta(days=1), time(), tz)
    query = (
        select(Slot, Doctor)
        .join(Doctor, col(Slot.doctor_id) == col(Doctor.id))
        .where(col(Slot.starts_at) >= start, col(Slot.starts_at) < end)
    )
    removed = kept = 0
    for slot, doctor in (await session.exec(query)).all():
        if closure.doctor_id not in (None, doctor.id):
            continue
        if closure.clinic_id not in (None, doctor.clinic_id):
            continue
        if slot.booked_count:
            kept += 1
        else:
            await session.delete(slot)
            removed += 1
    return removed, kept


async def generate_slots(session: AsyncSession, days: int, start: date | None = None) -> int:
    """Create slots from weekly schedules for the next ``days`` days (idempotent)."""
    start = start or now().date()
    created = 0
    rows = (
        await session.exec(
            select(Schedule, Doctor, Clinic)
            .join(Doctor, col(Schedule.doctor_id) == col(Doctor.id))
            .join(Clinic, col(Doctor.clinic_id) == col(Clinic.id))
            .where(Doctor.is_active, Clinic.is_active)
        )
    ).all()
    closures = (await session.exec(select(Closure))).all()

    def closed(day: date, doctor: Doctor) -> bool:
        return any(
            c.start_date <= day <= c.end_date
            and (c.doctor_id in (None, doctor.id))
            and (c.clinic_id in (None, doctor.clinic_id))
            for c in closures
        )

    existing = {
        (s.doctor_id, aware(s.starts_at))
        for s in (
            await session.exec(
                select(Slot).where(col(Slot.starts_at) >= datetime.combine(start, time(), UTC))
            )
        ).all()
    }
    for schedule, doctor, clinic in rows:
        tz = ZoneInfo(clinic.timezone)
        for offset in range(days):
            day = start + timedelta(days=offset)
            if day.weekday() != schedule.weekday:
                continue
            if schedule.effective_from and day < schedule.effective_from:
                continue
            if schedule.effective_to and day > schedule.effective_to:
                continue
            if closed(day, doctor):
                continue
            cursor = datetime.combine(day, schedule.start_time, tz)
            end = datetime.combine(day, schedule.end_time, tz)
            step = timedelta(minutes=schedule.slot_minutes)
            while cursor + step <= end:
                starts = cursor.astimezone(UTC)
                if (doctor.id, starts) not in existing:
                    session.add(
                        Slot(
                            doctor_id=doctor.id,
                            schedule_id=schedule.id,
                            starts_at=starts,
                            ends_at=starts + step,
                            capacity=schedule.capacity_per_slot,
                        )
                    )
                    existing.add((doctor.id, starts))
                    created += 1
                cursor += step
    await session.flush()
    return created


@dataclass
class SlotView:
    slot: Slot
    doctor: Doctor
    clinic: Clinic

    @property
    def remaining(self) -> int:
        return max(self.slot.capacity - self.slot.booked_count, 0)

    def as_dict(self) -> dict[str, object]:
        local = aware(self.slot.starts_at).astimezone(ZoneInfo(self.clinic.timezone))
        return {
            "id": str(self.slot.id),
            "starts_at": aware(self.slot.starts_at).isoformat(),
            "local_time": local.strftime("%a %d %b, %I:%M %p").replace(" 0", " "),
            "local_date": local.date().isoformat(),
            "local_hhmm": local.strftime("%H:%M"),
            "doctor": self.doctor.name,
            "doctor_id": str(self.doctor.id),
            "languages": self.doctor.languages,
            "clinic": self.clinic.name,
            "capacity": self.slot.capacity,
            "remaining": self.remaining,
        }


async def list_slots(
    session: AsyncSession,
    date_from: datetime,
    date_to: datetime,
    doctor_id: uuid.UUID | None = None,
    language: str | None = None,
    only_available: bool = True,
    limit: int = 200,
) -> list[SlotView]:
    await expire_holds(session)
    query = (
        select(Slot, Doctor, Clinic)
        .join(Doctor, col(Slot.doctor_id) == col(Doctor.id))
        .join(Clinic, col(Doctor.clinic_id) == col(Clinic.id))
        .where(col(Slot.starts_at) >= date_from, col(Slot.starts_at) < date_to)
        .order_by(col(Slot.starts_at))
    )
    if doctor_id:
        query = query.where(Slot.doctor_id == doctor_id)
    views = [SlotView(s, d, c) for s, d, c in (await session.exec(query)).all()]
    if language:
        views = [v for v in views if language in v.doctor.languages]
    if only_available:
        views = [v for v in views if v.remaining > 0]
    return views[:limit]


async def price_of(
    session: AsyncSession, package_id: uuid.UUID | None, add_on_ids: list[str]
) -> Decimal:
    total = Decimal("0")
    if package_id:
        pkg = await session.get(Package, package_id)
        total += pkg.price if pkg else Decimal("0")
    for add_on_id in add_on_ids:
        add_on = await session.get(AddOn, uuid.UUID(add_on_id))
        total += add_on.price if add_on else Decimal("0")
    return total


async def hold_slot(
    session: AsyncSession,
    *,
    slot_id: uuid.UUID,
    end_user_id: uuid.UUID,
    package_id: uuid.UUID | None,
    add_on_ids: list[str] | None = None,
    conversation_id: uuid.UUID | None = None,
    minutes: int = 10,
) -> SlotHold:
    await expire_holds(session)
    slot = await session.get(Slot, slot_id)
    if slot is None:
        raise BookingError("That slot doesn't exist.")
    if aware(slot.starts_at) <= now():
        raise BookingError("That time has already passed.")
    # One active hold per customer: a new choice releases the previous one.
    for previous in (
        await session.exec(
            select(SlotHold).where(
                SlotHold.end_user_id == end_user_id, SlotHold.status == HoldStatus.active
            )
        )
    ).all():
        if previous.slot_id == slot_id:
            previous.expires_at = now() + timedelta(minutes=minutes)
            previous.package_id = package_id or previous.package_id
            previous.add_on_ids = add_on_ids or previous.add_on_ids
            return previous
        previous.status = HoldStatus.released
        await _give_back(session, previous.slot_id)
    if not await _take_place(session, slot_id):
        raise BookingError("Sorry, that slot has just been taken. Please pick another time.")
    hold = SlotHold(
        slot_id=slot_id,
        end_user_id=end_user_id,
        package_id=package_id,
        add_on_ids=add_on_ids or [],
        conversation_id=conversation_id,
        expires_at=now() + timedelta(minutes=minutes),
    )
    session.add(hold)
    await session.flush()
    return hold


async def set_hold_add_ons(
    session: AsyncSession, hold: SlotHold, add_on_ids: list[str], user: Any
) -> None:
    """Choose add-ons for a held booking; each must fit the package and the patient."""
    from app.services import patients

    chosen: list[str] = []
    for add_on_id in add_on_ids:
        try:
            add_on = await session.get(AddOn, uuid.UUID(str(add_on_id)))
        except ValueError:
            add_on = None
        if add_on is None or not add_on.is_active:
            raise BookingError("That add-on isn't available.")
        if add_on.package_id not in (None, hold.package_id):
            raise BookingError(f"{add_on.name} can't be added to this package.")
        if not patients.eligible(add_on, user):
            raise BookingError(f"{add_on.name} isn't suitable for this patient.")
        chosen.append(str(add_on.id))
    hold.add_on_ids = chosen
    hold.add_ons_reviewed = True


async def release_hold(session: AsyncSession, hold: SlotHold) -> None:
    if hold.status == HoldStatus.active:
        hold.status = HoldStatus.released
        await _give_back(session, hold.slot_id)


async def confirm_hold(
    session: AsyncSession, hold: SlotHold, notes: str | None = None
) -> Appointment:
    if hold.status == HoldStatus.converted and hold.appointment_id:
        existing = await session.get(Appointment, hold.appointment_id)
        if existing:
            return existing
    if hold.status != HoldStatus.active or aware(hold.expires_at) <= now():
        if hold.status == HoldStatus.active:
            hold.status = HoldStatus.expired
            await _give_back(session, hold.slot_id)
        raise BookingError("That hold has expired. Please choose a time again.")
    if not hold.details_confirmed:
        raise BookingError("Please add or confirm the patient's details first.")
    from app.models import EndUser
    from app.services import patients

    user = await session.get(EndUser, hold.end_user_id)
    appt = Appointment(
        patient_details=patients.summary(user) if user else {},
        slot_id=hold.slot_id,
        end_user_id=hold.end_user_id,
        package_id=hold.package_id,
        conversation_id=hold.conversation_id,
        add_on_ids=hold.add_on_ids,
        status=AppointmentStatus.confirmed,
        notes=notes,
    )
    session.add(appt)
    await session.flush()
    hold.status = HoldStatus.converted
    hold.appointment_id = appt.id
    await schedule_follow_ups(session, appt)
    return appt


async def book_directly(
    session: AsyncSession,
    *,
    slot_id: uuid.UUID,
    end_user_id: uuid.UUID,
    package_id: uuid.UUID | None,
    add_on_ids: list[str] | None = None,
    conversation_id: uuid.UUID | None = None,
    status: AppointmentStatus = AppointmentStatus.pending,
    notes: str | None = None,
    allow_past: bool = False,
) -> Appointment:
    """Staff booking (no hold). Past slots only when ``allow_past`` (history import)."""
    slot = await session.get(Slot, slot_id)
    if slot is None:
        raise BookingError("That slot doesn't exist.")
    if not allow_past and aware(slot.starts_at) <= now():
        raise BookingError("That time has already passed.")
    if not await _take_place(session, slot_id):
        raise BookingError("That slot is full.")
    from app.models import EndUser
    from app.services import patients

    user = await session.get(EndUser, end_user_id)
    appt = Appointment(
        patient_details=patients.summary(user) if user and user.date_of_birth else {},
        slot_id=slot_id,
        end_user_id=end_user_id,
        package_id=package_id,
        add_on_ids=add_on_ids or [],
        conversation_id=conversation_id,
        status=status,
        notes=notes,
    )
    session.add(appt)
    await session.flush()
    if aware(slot.starts_at) > now():
        await schedule_follow_ups(session, appt)
    return appt


async def reschedule(
    session: AsyncSession, appt: Appointment, new_slot_id: uuid.UUID
) -> Appointment:
    if appt.status in (AppointmentStatus.cancelled, AppointmentStatus.completed):
        raise BookingError(f"A {appt.status.value} appointment can't be rescheduled.")
    if new_slot_id == appt.slot_id:
        return appt
    new_slot = await session.get(Slot, new_slot_id)
    if new_slot is None or aware(new_slot.starts_at) <= now():
        raise BookingError("Please choose a future slot.")
    if not await _take_place(session, new_slot_id):
        raise BookingError("That slot is full. Please pick another time.")
    await _give_back(session, appt.slot_id)
    appt.slot_id = new_slot_id
    appt.status = AppointmentStatus.rescheduled
    appt.updated_at = now()
    for f in (await session.exec(select(FollowUp).where(FollowUp.appointment_id == appt.id))).all():
        await session.delete(f)
    await session.flush()
    await schedule_follow_ups(session, appt)
    return appt


async def set_status(
    session: AsyncSession, appt: Appointment, status: AppointmentStatus
) -> Appointment:
    if status == AppointmentStatus.cancelled and appt.status != AppointmentStatus.cancelled:
        await _give_back(session, appt.slot_id)
        for f in (
            await session.exec(select(FollowUp).where(FollowUp.appointment_id == appt.id))
        ).all():
            await session.delete(f)
    appt.status = status
    appt.updated_at = now()
    return appt


async def schedule_follow_ups(session: AsyncSession, appt: Appointment) -> None:
    """Prep reminder the evening before and a document checklist two days before."""
    slot = await session.get(Slot, appt.slot_id)
    if slot is None:
        return
    starts = aware(slot.starts_at)
    end_user = appt.end_user_id
    from app.models import EndUser  # local import keeps the module graph simple

    user = await session.get(EndUser, end_user)
    workspace_id = user.workspace_id if user else None
    if workspace_id is None:
        return
    plans = [
        (FollowUpType.doc_checklist, starts - timedelta(days=2)),
        (FollowUpType.prep_reminder, starts - timedelta(hours=14)),
        (FollowUpType.results_ready, starts + timedelta(days=4)),
        (FollowUpType.post_visit, starts + timedelta(days=7)),
    ]
    for kind, due in plans:
        if kind in (FollowUpType.doc_checklist, FollowUpType.prep_reminder) and due <= now():
            continue
        session.add(
            FollowUp(
                workspace_id=workspace_id,
                type=kind,
                due_at=due,
                end_user_id=end_user,
                appointment_id=appt.id,
            )
        )
