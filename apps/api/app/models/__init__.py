"""SQLModel tables. Importing this package registers every table on SQLModel.metadata."""

from app.models.catalog import AddOn, Package
from app.models.chat import Conversation, EndUser, Message
from app.models.enums import (
    AccountRole,
    AppointmentStatus,
    ConversationStatus,
    DocumentStatus,
    FollowUpStatus,
    FollowUpType,
    HoldStatus,
    MessageRole,
    TicketPriority,
    TicketStatus,
)
from app.models.knowledge import KbChunk, KbDocument
from app.models.scheduling import (
    Appointment,
    Clinic,
    Closure,
    Doctor,
    Schedule,
    Slot,
    SlotHold,
)
from app.models.support import FollowUp, Ticket
from app.models.usage import UsageEvent
from app.models.workspace import Account, AgentConfig, Workspace

__all__ = [
    "Account",
    "AccountRole",
    "AddOn",
    "AgentConfig",
    "Appointment",
    "AppointmentStatus",
    "Clinic",
    "Closure",
    "Conversation",
    "ConversationStatus",
    "Doctor",
    "DocumentStatus",
    "EndUser",
    "FollowUp",
    "FollowUpStatus",
    "FollowUpType",
    "HoldStatus",
    "KbChunk",
    "KbDocument",
    "Message",
    "MessageRole",
    "Package",
    "Schedule",
    "Slot",
    "SlotHold",
    "Ticket",
    "TicketPriority",
    "TicketStatus",
    "UsageEvent",
    "Workspace",
]
