"""SQLModel tables. Importing this package registers every table on SQLModel.metadata."""

from app.models.catalog import AddOn, Package
from app.models.chat import Conversation, EndUser, Message
from app.models.enums import (
    AccountRole,
    AppointmentStatus,
    ConversationStatus,
    DocumentStatus,
    MessageRole,
)
from app.models.knowledge import KbChunk, KbDocument
from app.models.scheduling import Appointment, Clinic, Doctor, Schedule, Slot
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
    "Conversation",
    "ConversationStatus",
    "Doctor",
    "DocumentStatus",
    "EndUser",
    "KbChunk",
    "KbDocument",
    "Message",
    "MessageRole",
    "Package",
    "Schedule",
    "Slot",
    "UsageEvent",
    "Workspace",
]
