"""Team accounts, the signed-in user, and customers (end users)."""

import secrets
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, or_
from sqlmodel import col, select

from app.deps import AccountDep, AdminDep, SessionDep, WorkspaceDep
from app.models import (
    Account,
    AccountRole,
    Appointment,
    AppointmentStatus,
    Conversation,
    EndUser,
    Message,
    SlotHold,
    Ticket,
    TicketStatus,
)
from app.routers.admin_setup import account_out
from app.routers.common import iso, not_found
from app.routers.schemas import AccountPatch, EndUserPatch, PasswordChange
from app.security import hash_password, verify_password
from app.services import booking, patients
from app.services.appointments import appointment_rows

router = APIRouter(prefix="/api", tags=["admin"])


# ------------------------------------------------------------ team


@router.patch("/accounts/{account_id}")
async def update_account(
    account_id: uuid.UUID, body: AccountPatch, me: AdminDep, session: SessionDep
) -> dict[str, Any]:
    account = await session.get(Account, account_id)
    if account is None:
        raise not_found("Account")
    touches_owner = account.role == AccountRole.owner or body.role == AccountRole.owner
    if touches_owner and me.role != AccountRole.owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can change owners")
    if account.id == me.id and (body.is_active is False or (body.role and body.role != me.role)):
        raise HTTPException(status.HTTP_409_CONFLICT, "You can't demote or disable yourself")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(account, key, value)
    await session.commit()
    return account_out(account)


@router.post("/accounts/{account_id}/reset-password")
async def reset_password(
    account_id: uuid.UUID, me: AdminDep, session: SessionDep
) -> dict[str, str]:
    """Sets a one-time password to pass on to the teammate (no email service yet)."""
    account = await session.get(Account, account_id)
    if account is None:
        raise not_found("Account")
    if account.role == AccountRole.owner and me.role != AccountRole.owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can reset an owner")
    temporary = secrets.token_urlsafe(9)
    account.password_hash = hash_password(temporary)
    await session.commit()
    return {"temporary_password": temporary}


@router.post("/auth/password")
async def change_password(body: PasswordChange, me: AccountDep, session: SessionDep) -> dict:
    if not verify_password(body.current_password, me.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    me.password_hash = hash_password(body.new_password)
    await session.commit()
    return {"ok": True}


# ------------------------------------------------------------ customers


def user_out(u: EndUser) -> dict[str, Any]:
    return {
        "date_of_birth": u.date_of_birth.isoformat() if u.date_of_birth else None,
        "gender": u.gender,
        "nationality": u.nationality,
        "passport_number": patients.mask_id(u.passport_number),
        "details_consented_at": iso(u.details_consented_at),
        "id": str(u.id),
        "name": u.name,
        "email": u.email,
        "phone": u.phone,
        "country": u.country,
        "locale": u.locale,
        "tags": u.tags,
        "notes": u.notes,
        "anonymous": not (u.name or u.email or u.phone),
        "consented_at": iso(u.consented_at),
        "created_at": iso(u.created_at),
        "last_seen_at": iso(u.last_seen_at),
    }


@router.get("/end-users")
async def list_end_users(
    _: AccountDep,
    ws: WorkspaceDep,
    session: SessionDep,
    q: str | None = None,
    tag: str | None = None,
    language: str | None = None,
    has_booking: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    query = select(EndUser).where(EndUser.workspace_id == ws.id)
    if q:
        like = f"%{q.lower()}%"
        query = query.where(
            or_(
                func.lower(col(EndUser.name)).like(like),
                func.lower(col(EndUser.email)).like(like),
                col(EndUser.phone).like(like),
            )
        )
    if language:
        query = query.where(EndUser.locale == language)
    users = list(
        (await session.exec(query.order_by(col(EndUser.last_seen_at).desc().nulls_last()))).all()
    )
    if tag:
        users = [u for u in users if tag in u.tags]
    counts: dict[uuid.UUID, tuple[int, int]] = {}
    for appt in (await session.exec(select(Appointment))).all():
        total, upcoming = counts.get(appt.end_user_id, (0, 0))
        live = appt.status in (
            AppointmentStatus.pending,
            AppointmentStatus.confirmed,
            AppointmentStatus.rescheduled,
        )
        counts[appt.end_user_id] = (total + 1, upcoming + int(live))
    open_tickets = {
        t.end_user_id
        for t in (
            await session.exec(select(Ticket).where(Ticket.status != TicketStatus.resolved))
        ).all()
    }
    if has_booking is not None:
        users = [u for u in users if (counts.get(u.id, (0, 0))[0] > 0) == has_booking]
    page = users[offset : offset + limit]
    return {
        "total": len(users),
        "items": [
            {
                **user_out(u),
                "bookings": counts.get(u.id, (0, 0))[0],
                "upcoming": counts.get(u.id, (0, 0))[1],
                "open_ticket": u.id in open_tickets,
            }
            for u in page
        ],
    }


async def _user(session: SessionDep, user_id: uuid.UUID) -> EndUser:
    user = await session.get(EndUser, user_id)
    if user is None:
        raise not_found("Customer")
    return user


@router.get("/end-users/{user_id}")
async def end_user_detail(user_id: uuid.UUID, _: AccountDep, session: SessionDep) -> dict[str, Any]:
    user = await _user(session, user_id)
    conversations = []
    for c in (
        await session.exec(
            select(Conversation)
            .where(Conversation.end_user_id == user.id)
            .order_by(col(Conversation.updated_at).desc())
        )
    ).all():
        msgs = (
            await session.exec(
                select(Message)
                .where(Message.conversation_id == c.id)
                .order_by(col(Message.created_at))
            )
        ).all()
        first_user = next((m.text for m in msgs if m.role.value == "user"), None)
        conversations.append(
            {
                "id": str(c.id),
                "status": c.status.value,
                "messages": len(msgs),
                "first_message": first_user,
                "updated_at": iso(c.updated_at),
            }
        )
    tickets = (await session.exec(select(Ticket).where(Ticket.end_user_id == user.id))).all()
    return {
        "user": user_out(user),
        "conversations": conversations,
        "appointments": await appointment_rows(session, end_user_id=user.id),
        "tickets": [
            {
                "id": str(t.id),
                "number": f"T-{t.number}",
                "subject": t.subject,
                "status": t.status.value,
                "priority": t.priority.value,
                "created_at": iso(t.created_at),
            }
            for t in tickets
        ],
    }


@router.patch("/end-users/{user_id}")
async def update_end_user(
    user_id: uuid.UUID, body: EndUserPatch, _: AccountDep, session: SessionDep
) -> dict[str, Any]:
    user = await _user(session, user_id)
    for key, value in body.model_dump(exclude_unset=True).items():
        if key == "tags" and value is not None:
            value = sorted({t.strip() for t in value if t.strip()})
        setattr(user, key, value)
    await session.commit()
    return user_out(user)


@router.delete("/end-users/{user_id}")
async def delete_end_user_data(
    user_id: uuid.UUID, _: AdminDep, session: SessionDep
) -> dict[str, Any]:
    """PDPA erasure: deletes the customer's chats and contact details. Appointment rows stay
    (anonymised) so clinic capacity and records remain correct."""
    user = await _user(session, user_id)
    removed = 0
    for convo in (
        await session.exec(select(Conversation).where(Conversation.end_user_id == user.id))
    ).all():
        for msg in (
            await session.exec(select(Message).where(Message.conversation_id == convo.id))
        ).all():
            await session.delete(msg)
            removed += 1
        for appt in (
            await session.exec(select(Appointment).where(Appointment.conversation_id == convo.id))
        ).all():
            appt.conversation_id = None
        for ticket in (
            await session.exec(select(Ticket).where(Ticket.conversation_id == convo.id))
        ).all():
            ticket.conversation_id = None
        for hold in (
            await session.exec(select(SlotHold).where(SlotHold.conversation_id == convo.id))
        ).all():
            hold.conversation_id = None
        await session.flush()
        await session.delete(convo)
    for hold in (await session.exec(select(SlotHold).where(SlotHold.end_user_id == user.id))).all():
        await booking.release_hold(session, hold)
    for appt in (
        await session.exec(select(Appointment).where(Appointment.end_user_id == user.id))
    ).all():
        appt.notes = None
    user.name = user.email = user.phone = user.notes = user.country = None
    user.date_of_birth = user.gender = user.nationality = user.passport_number = None
    user.external_id = None
    user.tags = []
    user.attributes = {"erased_at": iso(booking.now())}
    await session.commit()
    return {"erased": True, "messages_deleted": removed}
