"""Admin endpoints for day-to-day work: appointments, tickets, follow-ups, inbox."""

import uuid
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status
from sqlmodel import col, select

from app.deps import AccountDep, SessionDep, WorkspaceDep
from app.models import (
    Account,
    Appointment,
    EndUser,
    FollowUp,
    FollowUpStatus,
    FollowUpType,
    Ticket,
)
from app.routers.common import not_found
from app.routers.schemas import (
    AppointmentIn,
    AppointmentPatch,
    FollowUpIn,
    RescheduleIn,
    TicketIn,
    TicketPatch,
)
from app.services import booking, tickets
from app.services.appointments import appointment_rows

router = APIRouter(prefix="/api", tags=["admin"])


def booking_error(exc: booking.BookingError) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(exc))


# ------------------------------------------------------------ appointments


@router.get("/appointments")
async def list_appointments(
    _: AccountDep,
    ws: WorkspaceDep,
    session: SessionDep,
    status_filter: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    doctor_id: uuid.UUID | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    """Appointments with customer, package, doctor and source. Dates are local (YYYY-MM-DD)."""
    tz = ZoneInfo(ws.timezone)

    def local(day: str | None, plus: int = 0) -> datetime | None:
        if not day:
            return None
        return datetime.combine(date.fromisoformat(day) + timedelta(days=plus), time(), tz)

    return await appointment_rows(
        session,
        status=status_filter,
        date_from=local(date_from),
        date_to=local(date_to, 1),
        doctor_id=doctor_id,
        q=q,
    )


@router.get("/appointments/summary")
async def appointment_summary(
    _: AccountDep, ws: WorkspaceDep, session: SessionDep
) -> dict[str, int]:
    tz = ZoneInfo(ws.timezone)
    today = datetime.now(tz).date()
    rows = await appointment_rows(session)
    live = {"pending", "confirmed", "rescheduled"}
    day = today.isoformat()
    return {
        "today": sum(r["local_date"] == day and r["status"] in live for r in rows),
        "upcoming": sum(r["local_date"] >= day and r["status"] in live for r in rows),
        "pending": sum(r["status"] == "pending" for r in rows),
        "completed": sum(r["status"] == "completed" for r in rows),
        "cancelled": sum(r["status"] == "cancelled" for r in rows),
        "no_show": sum(r["status"] == "no-show" for r in rows),
        "from_chat": sum(r["source"] == "chat" for r in rows),
    }


@router.post("/appointments", status_code=status.HTTP_201_CREATED)
async def create_appointment(
    body: AppointmentIn, me: AccountDep, session: SessionDep
) -> Appointment:
    """Staff booking. Past slots are allowed so history can be entered."""
    if await session.get(EndUser, body.end_user_id) is None:
        raise not_found("Customer")
    try:
        appt = await booking.book_directly(
            session,
            slot_id=body.slot_id,
            end_user_id=body.end_user_id,
            package_id=body.package_id,
            add_on_ids=[str(a) for a in body.add_on_ids],
            conversation_id=body.conversation_id,
            notes=body.notes,
            allow_past=True,
        )
    except booking.BookingError as exc:
        raise booking_error(exc) from exc
    appt.created_by_account_id = me.id
    await session.commit()
    return appt


async def _appointment(session: SessionDep, appointment_id: uuid.UUID) -> Appointment:
    appt = await session.get(Appointment, appointment_id)
    if appt is None:
        raise not_found("Appointment")
    return appt


@router.patch("/appointments/{appointment_id}")
async def update_appointment(
    appointment_id: uuid.UUID, body: AppointmentPatch, _: AccountDep, session: SessionDep
) -> Appointment:
    appt = await _appointment(session, appointment_id)
    if body.status is not None:
        await booking.set_status(session, appt, body.status)
    if body.notes is not None:
        appt.notes = body.notes
    await session.commit()
    return appt


@router.post("/appointments/{appointment_id}/reschedule")
async def reschedule_appointment(
    appointment_id: uuid.UUID, body: RescheduleIn, _: AccountDep, session: SessionDep
) -> Appointment:
    appt = await _appointment(session, appointment_id)
    try:
        await booking.reschedule(session, appt, body.slot_id)
    except booking.BookingError as exc:
        raise booking_error(exc) from exc
    await session.commit()
    return appt


# ------------------------------------------------------------ tickets and follow-ups


@router.get("/tickets")
async def list_tickets(
    _: AccountDep, ws: WorkspaceDep, session: SessionDep
) -> list[dict[str, Any]]:
    users = {u.id: u for u in (await session.exec(select(EndUser))).all()}
    staff = {a.id: a.full_name for a in (await session.exec(select(Account))).all()}
    tickets = (
        await session.exec(
            select(Ticket).where(Ticket.workspace_id == ws.id).order_by(col(Ticket.number).desc())
        )
    ).all()
    return [
        {
            **t.model_dump(mode="json"),
            "reference": f"T-{t.number}",
            "customer": users[t.end_user_id].name if t.end_user_id in users else None,
            "assignee": staff.get(t.assignee_id) if t.assignee_id else None,
        }
        for t in tickets
    ]


@router.post("/tickets", status_code=status.HTTP_201_CREATED)
async def create_ticket(
    body: TicketIn, _: AccountDep, ws: WorkspaceDep, session: SessionDep
) -> Ticket:
    ticket = await tickets.open_ticket(
        session,
        ws.id,
        subject=body.subject,
        summary=body.summary,
        category=body.category,
        priority=body.priority,
        conversation_id=body.conversation_id,
        end_user_id=body.end_user_id,
        appointment_id=body.appointment_id,
        assignee_id=body.assignee_id,
    )
    ticket.status = body.status
    ticket.resolution = body.resolution
    await session.commit()
    return ticket


@router.patch("/tickets/{ticket_id}")
async def update_ticket(
    ticket_id: uuid.UUID, body: TicketPatch, _: AccountDep, session: SessionDep
) -> Ticket:
    ticket = await session.get(Ticket, ticket_id)
    if ticket is None:
        raise not_found("Ticket")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(ticket, key, value)
    ticket.updated_at = booking.now()
    await session.commit()
    return ticket


@router.get("/follow-ups")
async def list_follow_ups(_: AccountDep, ws: WorkspaceDep, session: SessionDep) -> list[FollowUp]:
    return list(
        (
            await session.exec(
                select(FollowUp)
                .where(FollowUp.workspace_id == ws.id)
                .order_by(col(FollowUp.due_at))
            )
        ).all()
    )


@router.post("/follow-ups", status_code=status.HTTP_201_CREATED)
async def create_follow_up(
    body: FollowUpIn, _: AccountDep, ws: WorkspaceDep, session: SessionDep
) -> FollowUp:
    """A task for staff (call back, send estimate...). Customer messages are scheduled
    automatically when appointments are booked."""
    follow_up = FollowUp(
        workspace_id=ws.id,
        type=FollowUpType.staff_task,
        channel="staff",
        status=FollowUpStatus.done if body.done else FollowUpStatus.scheduled,
        due_at=datetime.combine(body.due_date, time(9), ZoneInfo(ws.timezone)),
        message=body.note,
        assignee_id=body.assignee_id,
        ticket_id=body.ticket_id,
        end_user_id=body.end_user_id,
        appointment_id=body.appointment_id,
    )
    session.add(follow_up)
    await session.commit()
    return follow_up
