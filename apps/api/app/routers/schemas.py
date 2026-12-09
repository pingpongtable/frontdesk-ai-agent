"""Request bodies. Responses are the SQLModel rows or small dicts."""

import uuid
from datetime import date, time
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, EmailStr, Field

from app.models import AccountRole, AppointmentStatus, TicketPriority, TicketStatus


class WorkspaceIn(BaseModel):
    name: str
    timezone: str = "UTC"


class OwnerIn(BaseModel):
    email: EmailStr
    full_name: str
    password: str = Field(min_length=8)


class SetupIn(BaseModel):
    workspace: WorkspaceIn
    owner: OwnerIn


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class AgentConfigIn(BaseModel):
    bot_name: str | None = None
    icon: str | None = None
    tone: str | None = None
    greeting: str | None = None
    allow_web: bool | None = None
    primary_model: str | None = None
    fallback_models: list[str] | None = None
    monthly_token_budget: int | None = None


class AccountIn(BaseModel):
    email: EmailStr
    full_name: str
    role: AccountRole = AccountRole.agent
    password: str = Field(min_length=8)
    is_active: bool = True


class PackageIn(BaseModel):
    code: str | None = None
    name: str
    description: str | None = None
    preparation: str | None = None
    price: Decimal
    currency: str = "SGD"
    duration_minutes: int | None = None
    is_active: bool = True


class AddOnIn(BaseModel):
    code: str | None = None
    name: str
    description: str | None = None
    price: Decimal
    currency: str = "SGD"
    package_id: uuid.UUID | None = None
    is_active: bool = True


class ClinicIn(BaseModel):
    name: str
    address: str | None = None
    phone: str | None = None
    timezone: str = "UTC"
    is_active: bool = True


class DoctorIn(BaseModel):
    clinic_id: uuid.UUID
    name: str
    specialty: str | None = None
    languages: list[str] = Field(default_factory=list)
    bio: str | None = None
    is_active: bool = True


class ScheduleIn(BaseModel):
    doctor_id: uuid.UUID
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    slot_minutes: int = Field(30, ge=5, le=480)
    capacity_per_slot: int = Field(1, ge=1)
    effective_from: date | None = None
    effective_to: date | None = None


class GenerateSlotsIn(BaseModel):
    days: int = Field(28, ge=1, le=120)
    days_back: int = Field(0, ge=0, le=90, description="Also create past slots (history)")


class KbDocumentIn(BaseModel):
    title: str
    content: str
    source_type: str = "text"
    source_uri: str | None = None


class AppointmentIn(BaseModel):
    end_user_id: uuid.UUID
    slot_id: uuid.UUID
    package_id: uuid.UUID | None = None
    add_on_ids: list[uuid.UUID] = Field(default_factory=list)
    conversation_id: uuid.UUID | None = None
    notes: str | None = None


class AppointmentPatch(BaseModel):
    status: AppointmentStatus | None = None
    notes: str | None = None


class RescheduleIn(BaseModel):
    slot_id: uuid.UUID


class TicketIn(BaseModel):
    subject: str
    summary: str | None = None
    category: str = "complaint"
    priority: TicketPriority = TicketPriority.medium
    status: TicketStatus = TicketStatus.open
    resolution: str | None = None
    end_user_id: uuid.UUID | None = None
    assignee_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    appointment_id: uuid.UUID | None = None


class TicketPatch(BaseModel):
    status: TicketStatus | None = None
    priority: TicketPriority | None = None
    assignee_id: uuid.UUID | None = None
    resolution: str | None = None


class FollowUpIn(BaseModel):
    note: str
    due_date: date
    assignee_id: uuid.UUID | None = None
    ticket_id: uuid.UUID | None = None
    end_user_id: uuid.UUID | None = None
    appointment_id: uuid.UUID | None = None
    done: bool = False


class AssignIn(BaseModel):
    account_id: uuid.UUID


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class WidgetSessionIn(BaseModel):
    anonymous_id: str | None = Field(None, max_length=200)
    name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    locale: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class ConsentIn(BaseModel):
    language: str = "en"


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    confirm: bool = Field(False, description="The customer pressed Confirm on a held booking")


class HoldIn(BaseModel):
    slot_id: uuid.UUID
    package_id: uuid.UUID | None = None
    add_on_ids: list[uuid.UUID] = Field(default_factory=list)
    conversation_id: uuid.UUID | None = None


class ConfirmIn(BaseModel):
    name: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
