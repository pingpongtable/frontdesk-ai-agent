import uuid
from datetime import datetime

from sqlalchemy import Text
from sqlmodel import Field, SQLModel

from app.models._base import created_at_field, id_field, pg_enum, tz_datetime_field
from app.models.enums import FollowUpStatus, FollowUpType, TicketPriority, TicketStatus


class Ticket(SQLModel, table=True):
    """A complaint or issue raised from a chat (or by staff), worked by the team."""

    __tablename__ = "tickets"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", ondelete="CASCADE", index=True)
    number: int = Field(index=True)  # human-facing, shown as T-<number>
    conversation_id: uuid.UUID | None = Field(
        default=None, foreign_key="conversations.id", ondelete="SET NULL", index=True
    )
    end_user_id: uuid.UUID | None = Field(
        default=None, foreign_key="end_users.id", ondelete="SET NULL", index=True
    )
    appointment_id: uuid.UUID | None = Field(
        default=None, foreign_key="appointments.id", ondelete="SET NULL"
    )
    assignee_id: uuid.UUID | None = Field(
        default=None, foreign_key="accounts.id", ondelete="SET NULL", index=True
    )
    category: str = Field(default="complaint", max_length=50)  # complaint | billing | other
    subject: str = Field(max_length=300)
    summary: str | None = Field(default=None, sa_type=Text)
    priority: TicketPriority = Field(
        default=TicketPriority.medium, sa_type=pg_enum(TicketPriority, "ticket_priority")
    )
    status: TicketStatus = Field(
        default=TicketStatus.open, sa_type=pg_enum(TicketStatus, "ticket_status")
    )
    resolution: str | None = Field(default=None, sa_type=Text)
    created_at: datetime = created_at_field()
    updated_at: datetime = created_at_field()


class FollowUp(SQLModel, table=True):
    """A scheduled message to a customer (reminders, results) or a task for staff."""

    __tablename__ = "follow_ups"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", ondelete="CASCADE", index=True)
    type: FollowUpType = Field(sa_type=pg_enum(FollowUpType, "follow_up_type"))
    status: FollowUpStatus = Field(
        default=FollowUpStatus.scheduled, sa_type=pg_enum(FollowUpStatus, "follow_up_status")
    )
    due_at: datetime = tz_datetime_field(index=True)
    channel: str = Field(default="chat", max_length=20)  # chat | email | sms | staff
    end_user_id: uuid.UUID | None = Field(
        default=None, foreign_key="end_users.id", ondelete="CASCADE", index=True
    )
    appointment_id: uuid.UUID | None = Field(
        default=None, foreign_key="appointments.id", ondelete="CASCADE", index=True
    )
    ticket_id: uuid.UUID | None = Field(default=None, foreign_key="tickets.id", ondelete="CASCADE")
    assignee_id: uuid.UUID | None = Field(
        default=None, foreign_key="accounts.id", ondelete="SET NULL"
    )
    message: str | None = Field(default=None, sa_type=Text)
    sent_at: datetime | None = tz_datetime_field(default=None)
    created_at: datetime = created_at_field()
