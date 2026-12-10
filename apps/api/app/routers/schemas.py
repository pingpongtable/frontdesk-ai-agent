"""Request bodies. Responses are the SQLModel rows or small dicts."""

import uuid
from datetime import date, time
from decimal import Decimal
from typing import Any, Literal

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
    eligibility: str | None = None
    category: str = "Health screening"
    min_age: int | None = Field(None, ge=0, le=120)
    max_age: int | None = Field(None, ge=0, le=120)
    gender: Literal["female", "male"] | None = None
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
    suggest_reason: str | None = Field(None, max_length=300)
    min_age: int | None = Field(None, ge=0, le=120)
    max_age: int | None = Field(None, ge=0, le=120)
    gender: Literal["female", "male"] | None = None
    is_active: bool = True


class ClinicIn(BaseModel):
    name: str
    address: str | None = None
    phone: str | None = None
    timezone: str = "UTC"
    opening_hours: dict[str, list[str] | None] = Field(default_factory=dict)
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


class AccountPatch(BaseModel):
    full_name: str | None = None
    role: AccountRole | None = None
    is_active: bool | None = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class EndUserPatch(BaseModel):
    date_of_birth: date | None = None
    gender: Literal["female", "male", "other"] | None = None
    nationality: str | None = Field(None, max_length=80)
    name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    country: str | None = None
    locale: str | None = None
    tags: list[str] | None = None
    notes: str | None = None


class AgentConfigFull(AgentConfigIn):
    alert_percent: int | None = Field(None, ge=1, le=100)
    starters: list[str] | None = None
    extra_instructions: str | None = None
    allowed_domains: list[str] | None = None
    handoff_confidence: float | None = Field(None, ge=0, le=1)


class PackagePatch(BaseModel):
    min_age: int | None = Field(None, ge=0, le=120)
    max_age: int | None = Field(None, ge=0, le=120)
    gender: Literal["female", "male"] | None = None
    code: str | None = None
    name: str | None = None
    description: str | None = None
    preparation: str | None = None
    eligibility: str | None = None
    category: str | None = None
    price: Decimal | None = None
    currency: str | None = None
    duration_minutes: int | None = None
    is_active: bool | None = None


class AddOnPatch(BaseModel):
    min_age: int | None = Field(None, ge=0, le=120)
    max_age: int | None = Field(None, ge=0, le=120)
    gender: Literal["female", "male"] | None = None
    suggest_reason: str | None = Field(None, max_length=300)
    name: str | None = None
    description: str | None = None
    price: Decimal | None = None
    package_id: uuid.UUID | None = None
    is_active: bool | None = None


class ClinicPatch(BaseModel):
    name: str | None = None
    address: str | None = None
    phone: str | None = None
    opening_hours: dict[str, list[str] | None] | None = None
    is_active: bool | None = None


class DoctorPatch(BaseModel):
    name: str | None = None
    specialty: str | None = None
    languages: list[str] | None = None
    is_active: bool | None = None


class SchedulePatch(BaseModel):
    weekday: int | None = Field(None, ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None
    slot_minutes: int | None = Field(None, ge=5, le=480)
    capacity_per_slot: int | None = Field(None, ge=1)


class ClosureIn(BaseModel):
    start_date: date
    end_date: date
    reason: str = Field(min_length=1, max_length=200)
    clinic_id: uuid.UUID | None = None
    doctor_id: uuid.UUID | None = None


class KbUrlIn(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    title: str | None = None


class KbTestIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


class UsageImportIn(BaseModel):
    rules: dict[str, Any]


class PatientDetailsIn(BaseModel):
    """The booking form. ``use_saved`` confirms details saved on an earlier visit."""

    use_saved: bool = False
    full_name: str | None = Field(None, max_length=200)
    date_of_birth: date | None = None
    gender: str | None = None
    phone: str | None = Field(None, max_length=40)
    email: str | None = Field(None, max_length=320)
    nationality: str | None = Field(None, max_length=80)
    passport_number: str | None = Field(None, max_length=40)
    consent: bool = Field(False, description="PDPA: agrees to the details being stored")


class AddOnChoiceIn(BaseModel):
    add_on_ids: list[str] = Field(default_factory=list)
