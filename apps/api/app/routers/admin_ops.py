"""Admin endpoints for day-to-day work: appointments, tickets, follow-ups, inbox."""

import uuid
from datetime import datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status
from sqlmodel import col, select

from app.deps import AccountDep, SessionDep, WorkspaceDep
from app.models import (
    Account,
    Appointment,
    Conversation,
    ConversationStatus,
    EndUser,
    FollowUp,
    FollowUpStatus,
    FollowUpType,
    Message,
    MessageRole,
    Ticket,
)
from app.routers.common import message_out, not_found
from app.routers.schemas import (
    AppointmentIn,
    AppointmentPatch,
    AssignIn,
    FollowUpIn,
    RescheduleIn,
    TextIn,
    TicketIn,
    TicketPatch,
)
from app.services import booking, tickets

router = APIRouter(prefix="/api", tags=["admin"])


def booking_error(exc: booking.BookingError) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(exc))


# ------------------------------------------------------------ appointments


@router.get("/appointments")
async def list_appointments(
    _: AccountDep, session: SessionDep, status_filter: str | None = None
) -> list[Appointment]:
    query = select(Appointment).order_by(col(Appointment.created_at).desc())
    if status_filter:
        query = query.where(Appointment.status == status_filter)
    return list((await session.exec(query)).all())


@router.post("/appointments", status_code=status.HTTP_201_CREATED)
async def create_appointment(
    body: AppointmentIn, _: AccountDep, session: SessionDep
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
async def list_tickets(_: AccountDep, ws: WorkspaceDep, session: SessionDep) -> list[Ticket]:
    return list(
        (
            await session.exec(
                select(Ticket)
                .where(Ticket.workspace_id == ws.id)
                .order_by(col(Ticket.number).desc())
            )
        ).all()
    )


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


# ------------------------------------------------------------ inbox


@router.get("/conversations")
async def list_conversations(
    _: AccountDep, ws: WorkspaceDep, session: SessionDep, status_filter: str | None = None
) -> list[dict[str, Any]]:
    query = (
        select(Conversation, EndUser)
        .join(EndUser, col(Conversation.end_user_id) == col(EndUser.id))
        .where(Conversation.workspace_id == ws.id)
        .order_by(col(Conversation.updated_at).desc())
        .limit(200)
    )
    if status_filter:
        query = query.where(Conversation.status == status_filter)
    return [
        {**c.model_dump(), "end_user": {"id": str(u.id), "name": u.name, "locale": u.locale}}
        for c, u in (await session.exec(query)).all()
    ]


async def _conversation(session: SessionDep, conversation_id: uuid.UUID) -> Conversation:
    convo = await session.get(Conversation, conversation_id)
    if convo is None:
        raise not_found("Conversation")
    return convo


@router.get("/conversations/{conversation_id}/messages")
async def conversation_messages(
    conversation_id: uuid.UUID, _: AccountDep, session: SessionDep
) -> list[dict[str, Any]]:
    await _conversation(session, conversation_id)
    rows = (
        await session.exec(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(col(Message.created_at))
        )
    ).all()
    return [message_out(m) for m in rows]


@router.post("/conversations/{conversation_id}/assign")
async def assign_conversation(
    conversation_id: uuid.UUID, body: AssignIn, _: AccountDep, session: SessionDep
) -> Conversation:
    convo = await _conversation(session, conversation_id)
    if await session.get(Account, body.account_id) is None:
        raise not_found("Account")
    convo.assigned_account_id = body.account_id
    convo.status = ConversationStatus.handed_off
    convo.updated_at = booking.now()
    await session.commit()
    return convo


@router.post("/conversations/{conversation_id}/messages", status_code=status.HTTP_201_CREATED)
async def staff_reply(
    conversation_id: uuid.UUID, body: TextIn, me: AccountDep, session: SessionDep
) -> dict[str, Any]:
    """A staff member writes in the chat. This takes the conversation over from the bot."""
    convo = await _conversation(session, conversation_id)
    if convo.status == ConversationStatus.open:
        convo.status = ConversationStatus.handed_off
    convo.assigned_account_id = convo.assigned_account_id or me.id
    convo.updated_at = booking.now()
    msg = Message(
        conversation_id=convo.id,
        role=MessageRole.staff,
        text=body.text,
        cards=[{"type": "staff", "id": str(me.id), "name": me.full_name}],
    )
    session.add(msg)
    await session.commit()
    return message_out(msg)


@router.post("/conversations/{conversation_id}/close")
async def close_conversation(
    conversation_id: uuid.UUID, _: AccountDep, session: SessionDep
) -> Conversation:
    convo = await _conversation(session, conversation_id)
    convo.status = ConversationStatus.closed
    convo.updated_at = booking.now()
    await session.commit()
    return convo


@router.post("/conversations/{conversation_id}/release")
async def release_to_bot(
    conversation_id: uuid.UUID, _: AccountDep, session: SessionDep
) -> Conversation:
    """Hand the conversation back to the bot."""
    convo = await _conversation(session, conversation_id)
    convo.status = ConversationStatus.open
    convo.updated_at = booking.now()
    await session.commit()
    return convo
