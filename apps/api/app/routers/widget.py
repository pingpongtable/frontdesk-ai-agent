"""Public chat-widget API. Visitors get an anonymous session token; customers (end users)
are created automatically on first contact."""

import asyncio
import json
import secrets
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlmodel import col, select

from app.agent.context import TurnContext
from app.agent.pipeline import ChatEngine
from app.agent.skills import appointment_card, hold_card
from app.deps import EndUserDep, SessionDep, WorkspaceDep
from app.models import (
    AddOn,
    AgentConfig,
    Conversation,
    ConversationStatus,
    EndUser,
    HoldStatus,
    Message,
    MessageRole,
    Package,
    SlotHold,
)
from app.routers.common import message_out, not_found
from app.routers.schemas import (
    AddOnChoiceIn,
    ChatIn,
    ConsentIn,
    HoldIn,
    PatientDetailsIn,
    WidgetSessionIn,
)
from app.security import create_token
from app.services import booking, patients

router = APIRouter(prefix="/api/widget", tags=["widget"])

LANGUAGES = [
    {"code": "en", "label": "English"},
    {"code": "zh", "label": "中文"},
    {"code": "ms", "label": "Bahasa Melayu"},
    {"code": "ta", "label": "தமிழ்"},
    {"code": "id", "label": "Bahasa Indonesia"},
]

STARTERS = ["Book a health screening", "Compare packages", "Can I use MediSave?"]


def chat_engine(request: Request) -> ChatEngine:
    engine: ChatEngine = request.app.state.chat_engine
    return engine


@router.get("/config")
async def widget_config(ws: WorkspaceDep, session: SessionDep) -> dict[str, Any]:
    config = (
        await session.exec(select(AgentConfig).where(AgentConfig.workspace_id == ws.id))
    ).first()
    return {
        "business": ws.name,
        "bot_name": config.bot_name if config else "Assistant",
        "icon": config.icon_url if config else None,
        "greeting": config.greeting if config else "Hi! How can I help you today?",
        "languages": LANGUAGES,
        "starters": (config.starters if config and config.starters else STARTERS),
        "emergency_number": "995",
    }


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def start_session(
    body: WidgetSessionIn, ws: WorkspaceDep, session: SessionDep
) -> dict[str, Any]:
    """Create or resume a visitor. The anonymous id is stored by the widget (localStorage)."""
    anonymous_id = body.anonymous_id or secrets.token_urlsafe(16)
    user = (
        await session.exec(
            select(EndUser).where(
                EndUser.workspace_id == ws.id, EndUser.external_id == anonymous_id
            )
        )
    ).first()
    if user is None:
        user = EndUser(workspace_id=ws.id, external_id=anonymous_id)
        session.add(user)
    for field in ("name", "email", "phone", "locale"):
        value = getattr(body, field)
        if value and not getattr(user, field):
            setattr(user, field, value)
    if body.attributes:
        user.attributes = {**user.attributes, **body.attributes}
    user.last_seen_at = booking.now()
    await session.commit()
    return {
        "token": create_token(user.id, "widget"),
        "end_user_id": str(user.id),
        "anonymous_id": anonymous_id,
        "consented": user.consented_at is not None,
        "locale": user.locale,
    }


@router.post("/consent")
async def give_consent(body: ConsentIn, user: EndUserDep, session: SessionDep) -> dict[str, Any]:
    """PDPA consent from the start screen, with the chosen language."""
    user.consented_at = booking.now()
    user.locale = body.language
    await session.commit()
    return {"consented": True, "locale": user.locale}


async def _own_conversation(
    session: SessionDep, user: EndUser, conversation_id: uuid.UUID
) -> Conversation:
    convo = await session.get(Conversation, conversation_id)
    if convo is None or convo.end_user_id != user.id:
        raise not_found("Conversation")
    return convo


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
async def open_conversation(
    user: EndUserDep, ws: WorkspaceDep, session: SessionDep, new: bool = False
) -> dict[str, Any]:
    """Resume the visitor's latest conversation that isn't closed, or start one."""
    convo = None
    if not new:
        convo = (
            await session.exec(
                select(Conversation)
                .where(
                    Conversation.end_user_id == user.id,
                    Conversation.status != ConversationStatus.closed,
                )
                .order_by(col(Conversation.updated_at).desc())
            )
        ).first()
    if convo is None:
        convo = Conversation(workspace_id=ws.id, end_user_id=user.id)
        session.add(convo)
        await session.commit()
    return {"id": str(convo.id), "status": convo.status.value}


@router.get("/conversations/{conversation_id}/messages")
async def get_messages(
    conversation_id: uuid.UUID, user: EndUserDep, session: SessionDep
) -> dict[str, Any]:
    convo = await _own_conversation(session, user, conversation_id)
    rows = (
        await session.exec(
            select(Message)
            .where(Message.conversation_id == convo.id, Message.role != MessageRole.system)
            .order_by(col(Message.created_at))
        )
    ).all()
    # System notes are for staff; the customer sees the handoff banner instead.
    return {"status": convo.status.value, "messages": [message_out(m) for m in rows]}


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.post("/conversations/{conversation_id}/messages", response_model=None)
async def send_message(
    conversation_id: uuid.UUID,
    body: ChatIn,
    request: Request,
    user: EndUserDep,
    ws: WorkspaceDep,
    session: SessionDep,
) -> dict[str, Any] | StreamingResponse:
    """Send a customer message. Replies are streamed as server-sent events when the client
    sends ``Accept: text/event-stream``; otherwise the whole reply comes back as JSON.

    The reply is generated and checked (guardrails, grounding) before streaming starts, so
    nothing unchecked is ever shown.
    """
    convo = await _own_conversation(session, user, conversation_id)
    if convo.status == ConversationStatus.closed:
        raise HTTPException(status.HTTP_409_CONFLICT, "This conversation is closed")
    outcome = await chat_engine(request).handle(
        session, ws, user, convo, body.text, confirmed=body.confirm
    )
    await session.commit()
    result: dict[str, Any] = {
        "user_message": message_out(outcome.user_message),
        "reply": message_out(outcome.reply) if outcome.reply else None,
        "intent": outcome.intent,
        "language": outcome.language,
        "handoff": outcome.handoff,
        "guardrail": outcome.guardrail,
        "status": convo.status.value,
    }
    if "text/event-stream" not in request.headers.get("accept", ""):
        return result

    async def events() -> AsyncIterator[str]:
        yield _sse(
            "meta",
            {k: result[k] for k in ("user_message", "intent", "language", "guardrail")},
        )
        reply = result["reply"]
        if reply:
            words = reply["text"].split(" ")
            for i in range(0, len(words), 3):
                chunk = " ".join(words[i : i + 3]) + (" " if i + 3 < len(words) else "")
                yield _sse("delta", {"text": chunk})
                await asyncio.sleep(0.015)
        yield _sse(
            "done", {"reply": reply, "handoff": result["handoff"], "status": result["status"]}
        )

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/conversations/{conversation_id}/handoff")
async def request_person(
    conversation_id: uuid.UUID, user: EndUserDep, session: SessionDep
) -> dict[str, Any]:
    """The customer pressed "Talk to a person"."""
    from app.agent import guardrails as g

    convo = await _own_conversation(session, user, conversation_id)
    msg = None
    if convo.status == ConversationStatus.open:
        convo.status = ConversationStatus.handed_off
        convo.updated_at = booking.now()
        msg = Message(
            conversation_id=convo.id,
            role=MessageRole.assistant,
            text=g.say(g.HANDOFF, user.locale or "en"),
            intent="human",
            model="guardrail",
        )
        session.add(msg)
        session.add(
            Message(
                conversation_id=convo.id,
                role=MessageRole.system,
                text="Customer asked for a person.",
            )
        )
        await session.commit()
    return {"status": convo.status.value, "message": message_out(msg) if msg else None}


# ------------------------------------------------------------ booking UI


@router.get("/packages")
async def widget_packages(ws: WorkspaceDep, session: SessionDep) -> list[dict[str, Any]]:
    packages = (
        await session.exec(select(Package).where(Package.workspace_id == ws.id, Package.is_active))
    ).all()
    add_ons = (
        await session.exec(select(AddOn).where(AddOn.workspace_id == ws.id, AddOn.is_active))
    ).all()
    return [
        {
            "id": str(p.id),
            "name": p.name,
            "description": p.description,
            "preparation": p.preparation,
            "price": f"{p.price:.2f}",
            "currency": p.currency,
            "duration_minutes": p.duration_minutes,
            "add_ons": [
                {"id": str(a.id), "name": a.name, "price": f"{a.price:.2f}"}
                for a in add_ons
                if a.package_id in (None, p.id)
            ],
        }
        for p in packages
    ]


@router.get("/slots")
async def widget_slots(
    ws: WorkspaceDep,
    session: SessionDep,
    _: EndUserDep,
    from_date: str | None = None,
    days: int = 7,
    language: str | None = None,
) -> list[dict[str, Any]]:
    tz = ZoneInfo(ws.timezone)
    day = datetime.fromisoformat(from_date).date() if from_date else datetime.now(tz).date()
    start = max(datetime.combine(day, datetime.min.time(), tz), datetime.now(UTC))
    end = datetime.combine(day, datetime.min.time(), tz) + timedelta(days=min(days, 14))
    views = await booking.list_slots(session, start, end, language=language, only_available=False)
    await session.commit()
    return [v.as_dict() for v in views]


def _ctx(request: Request, session: SessionDep, ws: Any, user: EndUser, convo: Any) -> TurnContext:
    engine = chat_engine(request)
    return TurnContext(
        session=session,
        settings=engine.settings,
        workspace=ws,
        config=AgentConfig(workspace_id=ws.id, primary_model=""),
        end_user=user,
        conversation=convo,
        embedder=engine.embedder,
    )


async def _conversation_for(
    session: SessionDep, user: EndUser, ws: Any, conversation_id: uuid.UUID | None
) -> Conversation:
    if conversation_id:
        return await _own_conversation(session, user, conversation_id)
    convo = Conversation(workspace_id=ws.id, end_user_id=user.id)
    session.add(convo)
    await session.flush()
    return convo


@router.post("/holds", status_code=status.HTTP_201_CREATED)
async def create_hold(
    body: HoldIn, request: Request, user: EndUserDep, ws: WorkspaceDep, session: SessionDep
) -> dict[str, Any]:
    """The customer picked a slot in the picker: hold it for 10 minutes."""
    convo = await _conversation_for(session, user, ws, body.conversation_id)
    try:
        hold = await booking.hold_slot(
            session,
            slot_id=body.slot_id,
            end_user_id=user.id,
            package_id=body.package_id,
            add_on_ids=[str(a) for a in body.add_on_ids],
            conversation_id=convo.id,
            minutes=chat_engine(request).settings.hold_minutes,
        )
    except booking.BookingError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    card = await hold_card(_ctx(request, session, ws, user, convo), hold)
    msg = Message(
        conversation_id=convo.id,
        role=MessageRole.assistant,
        text="I'm holding this time for you for 10 minutes. Please add or confirm the "
        "patient's details below. Nothing is booked until you confirm.",
        cards=[{"type": "hold", **card}],
        intent="booking",
        model="ui",
    )
    session.add(msg)
    await session.commit()
    return {"hold": card, "message": message_out(msg)}


async def _own_hold(session: SessionDep, user: EndUser, hold_id: uuid.UUID) -> SlotHold:
    hold = await session.get(SlotHold, hold_id)
    if hold is None or hold.end_user_id != user.id:
        raise not_found("Hold")
    return hold


async def _store_hold_card(session: SessionDep, convo: Conversation, card: dict[str, Any]) -> None:
    """Keep the hold card saved on its chat message up to date with the booking step, so
    the chat history (and the widget's polling) shows the current step."""
    rows = (
        await session.exec(
            select(Message)
            .where(Message.conversation_id == convo.id, Message.role == MessageRole.assistant)
            .order_by(col(Message.created_at).desc())
            .limit(50)
        )
    ).all()
    for msg in rows:
        if any(c.get("type") == "hold" and c.get("hold_id") == card["hold_id"] for c in msg.cards):
            msg.cards = [
                {"type": "hold", **card}
                if c.get("type") == "hold" and c.get("hold_id") == card["hold_id"]
                else c
                for c in msg.cards
            ]


@router.get("/me")
async def my_details(user: EndUserDep) -> dict[str, Any]:
    """Saved patient details (ID numbers masked), so returning customers can confirm them."""
    return patients.summary(user)


@router.put("/holds/{hold_id}/details")
async def hold_details(
    hold_id: uuid.UUID,
    body: PatientDetailsIn,
    request: Request,
    user: EndUserDep,
    ws: WorkspaceDep,
    session: SessionDep,
) -> dict[str, Any]:
    """Step 1 of a booking: enter the patient's details, or confirm saved ones."""
    hold = await _own_hold(session, user, hold_id)
    package = await session.get(Package, hold.package_id) if hold.package_id else None
    if body.use_saved:
        if not patients.complete(user):
            raise HTTPException(status.HTTP_409_CONFLICT, "No saved details yet")
        if package and not patients.eligible(package, user):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                {"date_of_birth": f"{package.name} isn't available for this patient."},
            )
    else:
        if not body.consent:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                {"consent": "Please agree to us storing your details for this booking."},
            )
        if not (body.full_name and body.date_of_birth and body.phone and body.nationality):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                {"form": "Please fill in name, date of birth, phone and nationality."},
            )
        details = patients.DetailsInput(
            full_name=body.full_name,
            date_of_birth=body.date_of_birth,
            gender=body.gender or None,
            phone=body.phone,
            email=body.email or None,
            nationality=body.nationality,
            passport_number=body.passport_number,
        )
        try:
            patients.validate(details, package)
        except patients.DetailsError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, exc.errors) from exc
        patients.apply(user, details)
    hold.details_confirmed = True
    convo = await _conversation_for(session, user, ws, hold.conversation_id)
    card = await hold_card(_ctx(request, session, ws, user, convo), hold)
    await _store_hold_card(session, convo, card)
    await session.commit()
    return {"hold": card}


@router.put("/holds/{hold_id}/add-ons")
async def hold_add_ons(
    hold_id: uuid.UUID,
    body: AddOnChoiceIn,
    request: Request,
    user: EndUserDep,
    ws: WorkspaceDep,
    session: SessionDep,
) -> dict[str, Any]:
    """Step 2: accept suggested add-ons (or none)."""
    hold = await _own_hold(session, user, hold_id)
    try:
        await booking.set_hold_add_ons(session, hold, body.add_on_ids, user)
    except booking.BookingError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    convo = await _conversation_for(session, user, ws, hold.conversation_id)
    card = await hold_card(_ctx(request, session, ws, user, convo), hold)
    await _store_hold_card(session, convo, card)
    await session.commit()
    return {"hold": card}


@router.post("/holds/{hold_id}/confirm")
async def confirm_hold(
    hold_id: uuid.UUID,
    request: Request,
    user: EndUserDep,
    ws: WorkspaceDep,
    session: SessionDep,
) -> dict[str, Any]:
    """The customer pressed Confirm on the summary: book it."""
    hold = await _own_hold(session, user, hold_id)
    try:
        appt = await booking.confirm_hold(session, hold)
    except booking.BookingError as exc:
        await session.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    convo = await _conversation_for(session, user, ws, hold.conversation_id)
    card = await appointment_card(_ctx(request, session, ws, user, convo), appt)
    msg = Message(
        conversation_id=convo.id,
        role=MessageRole.assistant,
        text="You're booked. I'll remind you how to prepare before your visit.",
        cards=[{"type": "booked", **card}],
        intent="booking",
        model="ui",
    )
    session.add(msg)
    await session.commit()
    return {"appointment": card, "message": message_out(msg)}


@router.delete("/holds/{hold_id}")
async def release_hold(hold_id: uuid.UUID, user: EndUserDep, session: SessionDep) -> dict[str, str]:
    hold = await _own_hold(session, user, hold_id)
    await booking.release_hold(session, hold)
    await session.commit()
    return {"status": hold.status.value if hold.status != HoldStatus.active else "active"}
