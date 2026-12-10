import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Text
from sqlmodel import Field, SQLModel

from app.models._base import created_at_field, id_field, pg_enum, tz_datetime_field
from app.models.enums import ConversationStatus, MessageRole


class EndUser(SQLModel, table=True):
    """A customer, created automatically the first time they chat."""

    __tablename__ = "end_users"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", ondelete="CASCADE", index=True)
    external_id: str | None = Field(default=None, max_length=200, index=True)
    name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320, index=True)
    phone: str | None = Field(default=None, max_length=50)
    locale: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default=None, max_length=80)
    # Patient details collected for bookings, saved only after the customer agrees.
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=20)  # female | male | other
    nationality: str | None = Field(default=None, max_length=80)
    passport_number: str | None = Field(default=None, max_length=40)  # never sent to models
    details_consented_at: datetime | None = tz_datetime_field(default=None)
    tags: list[str] = Field(default_factory=list, sa_type=JSON)
    notes: str | None = Field(default=None, sa_type=Text)
    attributes: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    created_at: datetime = created_at_field()
    last_seen_at: datetime | None = tz_datetime_field(default=None)
    consented_at: datetime | None = tz_datetime_field(default=None)


class Conversation(SQLModel, table=True):
    __tablename__ = "conversations"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", ondelete="CASCADE", index=True)
    end_user_id: uuid.UUID = Field(foreign_key="end_users.id", ondelete="CASCADE", index=True)
    assigned_account_id: uuid.UUID | None = Field(
        default=None, foreign_key="accounts.id", ondelete="SET NULL"
    )
    channel: str = Field(default="widget", max_length=50)
    status: ConversationStatus = Field(
        default=ConversationStatus.open,
        sa_type=pg_enum(ConversationStatus, "conversation_status"),
    )
    created_at: datetime = created_at_field()
    updated_at: datetime = created_at_field()


class Message(SQLModel, table=True):
    __tablename__ = "messages"

    id: uuid.UUID = id_field()
    conversation_id: uuid.UUID = Field(
        foreign_key="conversations.id", ondelete="CASCADE", index=True
    )
    role: MessageRole = Field(sa_type=pg_enum(MessageRole, "message_role"))
    text: str = Field(sa_type=Text)
    sources: list[dict[str, Any]] = Field(default_factory=list, sa_type=JSON)
    # UI payloads shown with the message: slot picker, hold summary, booking, ticket, actions.
    cards: list[dict[str, Any]] = Field(default_factory=list, sa_type=JSON)
    intent: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=200)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int | None = None
    created_at: datetime = created_at_field()
