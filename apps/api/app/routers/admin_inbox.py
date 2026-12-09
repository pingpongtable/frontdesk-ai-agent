"""The staff inbox: live and past chats, takeover and hand back."""

import uuid
from typing import Any

from fastapi import APIRouter
from sqlalchemy import func, or_
from sqlmodel import col, select

from app.deps import AccountDep, SessionDep, WorkspaceDep
from app.models import (
    Account,
    Appointment,
    Conversation,
    ConversationStatus,
    EndUser,
    Message,
    MessageRole,
    Ticket,
)
from app.routers.common import iso, message_out, not_found
from app.routers.schemas import AssignIn, TextIn
from app.services import booking

router = APIRouter(prefix="/api", tags=["inbox"])

VIEWS = ("all", "bot", "needs_person", "human", "closed")


def view_of(c: Conversation) -> str:
    if c.status == ConversationStatus.closed:
        return "closed"
    if c.status == ConversationStatus.open:
        return "bot"
    return "human" if c.assigned_account_id else "needs_person"


@router.get("/conversations")
async def list_conversations(
    me: AccountDep,
    ws: WorkspaceDep,
    session: SessionDep,
    view: str = "all",
    q: str | None = None,
    mine: bool = False,
    limit: int = 100,
) -> dict[str, Any]:
    query = (
        select(Conversation, EndUser)
        .join(EndUser, col(Conversation.end_user_id) == col(EndUser.id))
        .where(Conversation.workspace_id == ws.id)
        .order_by(col(Conversation.updated_at).desc())
    )
    if q:
        like = f"%{q.lower()}%"
        matching = select(Message.conversation_id).where(func.lower(Message.text).like(like))
        query = query.where(
            or_(func.lower(col(EndUser.name)).like(like), col(Conversation.id).in_(matching))
        )
    rows = (await session.exec(query)).all()
    counts = dict.fromkeys(VIEWS, 0)
    for c, _ in rows:
        counts["all"] += c.status != ConversationStatus.closed
        counts[view_of(c)] += 1
    if view != "all":
        rows = [(c, u) for c, u in rows if view_of(c) == view]
    else:
        rows = [(c, u) for c, u in rows if c.status != ConversationStatus.closed]
    if mine:
        rows = [(c, u) for c, u in rows if c.assigned_account_id == me.id]
    rows = rows[:limit]
    ids = [c.id for c, _ in rows]
    last: dict[uuid.UUID, Message] = {}
    message_counts: dict[uuid.UUID, int] = {}
    if ids:
        for msg in (
            await session.exec(
                select(Message)
                .where(col(Message.conversation_id).in_(ids), Message.role != MessageRole.system)
                .order_by(col(Message.created_at))
            )
        ).all():
            last[msg.conversation_id] = msg
            message_counts[msg.conversation_id] = message_counts.get(msg.conversation_id, 0) + 1
    tickets = {
        t.conversation_id: t
        for t in (
            await session.exec(select(Ticket).where(col(Ticket.conversation_id).in_(ids)))
        ).all()
    }
    booked = {
        a.conversation_id
        for a in (
            await session.exec(select(Appointment).where(col(Appointment.conversation_id).in_(ids)))
        ).all()
    }
    staff = {a.id: a.full_name for a in (await session.exec(select(Account))).all()}
    items = []
    for c, u in rows:
        m = last.get(c.id)
        t = tickets.get(c.id)
        items.append(
            {
                "id": str(c.id),
                "status": c.status.value,
                "view": view_of(c),
                "channel": c.channel,
                "updated_at": iso(c.updated_at),
                "end_user": {
                    "id": str(u.id),
                    "name": u.name,
                    "locale": u.locale,
                    "label": u.name or f"Visitor {str(u.id)[:4].upper()}",
                },
                "last_message": {"text": m.text[:160], "role": m.role.value} if m else None,
                "messages": message_counts.get(c.id, 0),
                "ticket": f"T-{t.number}" if t else None,
                "booked": c.id in booked,
                "assigned": staff.get(c.assigned_account_id) if c.assigned_account_id else None,
            }
        )
    return {"counts": counts, "items": items}


async def _conversation(session: SessionDep, conversation_id: uuid.UUID) -> Conversation:
    convo = await session.get(Conversation, conversation_id)
    if convo is None:
        raise not_found("Conversation")
    return convo


@router.get("/conversations/{conversation_id}")
async def conversation_detail(
    conversation_id: uuid.UUID, _: AccountDep, session: SessionDep
) -> dict[str, Any]:
    convo = await _conversation(session, conversation_id)
    user = await session.get(EndUser, convo.end_user_id)
    messages = (
        await session.exec(
            select(Message)
            .where(Message.conversation_id == convo.id)
            .order_by(col(Message.created_at))
        )
    ).all()
    tickets = (await session.exec(select(Ticket).where(Ticket.conversation_id == convo.id))).all()
    assigned = (
        await session.get(Account, convo.assigned_account_id) if convo.assigned_account_id else None
    )
    return {
        "id": str(convo.id),
        "status": convo.status.value,
        "view": view_of(convo),
        "channel": convo.channel,
        "created_at": iso(convo.created_at),
        "assigned": {"id": str(assigned.id), "name": assigned.full_name} if assigned else None,
        "end_user": {
            "id": str(user.id) if user else None,
            "name": user.name if user else None,
            "email": user.email if user else None,
            "phone": user.phone if user else None,
            "locale": user.locale if user else None,
            "consented_at": iso(user.consented_at) if user else None,
        },
        "messages": [message_out(m) for m in messages],
        "tickets": [
            {
                "id": str(t.id),
                "number": f"T-{t.number}",
                "subject": t.subject,
                "status": t.status.value,
                "priority": t.priority.value,
                "category": t.category,
            }
            for t in tickets
        ],
    }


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


def _note(convo: Conversation, text: str) -> Message:
    return Message(conversation_id=convo.id, role=MessageRole.system, text=text)


@router.post("/conversations/{conversation_id}/takeover")
async def take_over(
    conversation_id: uuid.UUID, me: AccountDep, session: SessionDep
) -> dict[str, Any]:
    """The signed-in staff member takes the chat from the bot (or from the queue)."""
    convo = await _conversation(session, conversation_id)
    convo.status = ConversationStatus.handed_off
    convo.assigned_account_id = me.id
    convo.updated_at = booking.now()
    session.add(_note(convo, f"{me.full_name} took over."))
    await session.commit()
    return {"status": convo.status.value, "view": view_of(convo)}


@router.post("/conversations/{conversation_id}/assign")
async def assign_conversation(
    conversation_id: uuid.UUID, body: AssignIn, me: AccountDep, session: SessionDep
) -> dict[str, Any]:
    convo = await _conversation(session, conversation_id)
    account = await session.get(Account, body.account_id)
    if account is None:
        raise not_found("Account")
    convo.assigned_account_id = account.id
    convo.status = ConversationStatus.handed_off
    convo.updated_at = booking.now()
    session.add(_note(convo, f"{me.full_name} assigned this chat to {account.full_name}."))
    await session.commit()
    return {"status": convo.status.value, "view": view_of(convo)}


@router.post("/conversations/{conversation_id}/release")
async def hand_back(
    conversation_id: uuid.UUID, me: AccountDep, session: SessionDep
) -> dict[str, Any]:
    """Hand the conversation back to the bot."""
    convo = await _conversation(session, conversation_id)
    convo.status = ConversationStatus.open
    convo.assigned_account_id = None
    convo.updated_at = booking.now()
    session.add(_note(convo, f"{me.full_name} handed the chat back to the bot."))
    await session.commit()
    return {"status": convo.status.value, "view": view_of(convo)}


@router.post("/conversations/{conversation_id}/close")
async def close_conversation(
    conversation_id: uuid.UUID, me: AccountDep, session: SessionDep
) -> dict[str, Any]:
    convo = await _conversation(session, conversation_id)
    convo.status = ConversationStatus.closed
    convo.updated_at = booking.now()
    session.add(_note(convo, f"{me.full_name} closed the chat."))
    await session.commit()
    return {"status": convo.status.value, "view": view_of(convo)}


@router.post("/conversations/{conversation_id}/messages", status_code=201)
async def staff_reply(
    conversation_id: uuid.UUID, body: TextIn, me: AccountDep, session: SessionDep
) -> dict[str, Any]:
    """A staff member writes in the chat. Writing takes the conversation over from the bot."""
    convo = await _conversation(session, conversation_id)
    if convo.status == ConversationStatus.open or convo.assigned_account_id is None:
        if convo.status == ConversationStatus.open:
            session.add(_note(convo, f"{me.full_name} took over."))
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
