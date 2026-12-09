from enum import StrEnum


class AccountRole(StrEnum):
    owner = "owner"
    admin = "admin"
    agent = "agent"


class ConversationStatus(StrEnum):
    open = "open"
    handed_off = "handed_off"
    closed = "closed"


class MessageRole(StrEnum):
    user = "user"
    assistant = "assistant"
    staff = "staff"
    system = "system"
    tool = "tool"


class DocumentStatus(StrEnum):
    pending = "pending"
    processing = "processing"
    ready = "ready"
    failed = "failed"


class AppointmentStatus(StrEnum):
    pending = "pending"
    confirmed = "confirmed"
    rescheduled = "rescheduled"
    cancelled = "cancelled"
    completed = "completed"
    no_show = "no-show"
