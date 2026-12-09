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


class TicketStatus(StrEnum):
    open = "open"
    pending_customer = "pending_customer"
    resolved = "resolved"
    closed = "closed"


class TicketPriority(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"


class FollowUpType(StrEnum):
    prep_reminder = "prep_reminder"
    doc_checklist = "doc_checklist"
    results_ready = "results_ready"
    post_visit = "post_visit"
    staff_task = "staff_task"


class FollowUpStatus(StrEnum):
    scheduled = "scheduled"
    sent = "sent"
    done = "done"
    cancelled = "cancelled"
    failed = "failed"


class HoldStatus(StrEnum):
    active = "active"
    converted = "converted"
    expired = "expired"
    released = "released"
