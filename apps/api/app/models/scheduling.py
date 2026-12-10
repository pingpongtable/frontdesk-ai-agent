import uuid
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import JSON, CheckConstraint, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models._base import created_at_field, id_field, pg_enum, tz_datetime_field
from app.models.enums import AppointmentStatus, HoldStatus


class Clinic(SQLModel, table=True):
    __tablename__ = "clinics"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", ondelete="CASCADE", index=True)
    name: str = Field(max_length=200)
    address: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=50)
    timezone: str = Field(default="UTC", max_length=64)
    # {"0": ["07:30", "17:00"], ..., "6": null}: weekday -> opening and closing time.
    opening_hours: dict[str, list[str] | None] = Field(default_factory=dict, sa_type=JSON)
    is_active: bool = True


class Doctor(SQLModel, table=True):
    __tablename__ = "doctors"

    id: uuid.UUID = id_field()
    clinic_id: uuid.UUID = Field(foreign_key="clinics.id", ondelete="CASCADE", index=True)
    name: str = Field(max_length=200)
    specialty: str | None = Field(default=None, max_length=200)
    languages: list[str] = Field(default_factory=list, sa_type=JSON)
    bio: str | None = Field(default=None, sa_type=Text)
    is_active: bool = True


class Schedule(SQLModel, table=True):
    """Weekly recurring availability used to generate slots."""

    __tablename__ = "schedules"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_schedules_weekday"),
        CheckConstraint("end_time > start_time", name="ck_schedules_time_order"),
    )

    id: uuid.UUID = id_field()
    doctor_id: uuid.UUID = Field(foreign_key="doctors.id", ondelete="CASCADE", index=True)
    weekday: int  # 0 = Monday
    start_time: time
    end_time: time
    slot_minutes: int = 30
    capacity_per_slot: int = 1
    effective_from: date | None = None
    effective_to: date | None = None


class Slot(SQLModel, table=True):
    __tablename__ = "slots"
    __table_args__ = (
        UniqueConstraint("doctor_id", "starts_at", name="uq_slots_doctor_starts_at"),
        CheckConstraint("booked_count >= 0 AND booked_count <= capacity", name="ck_slots_capacity"),
    )

    id: uuid.UUID = id_field()
    doctor_id: uuid.UUID = Field(foreign_key="doctors.id", ondelete="CASCADE", index=True)
    schedule_id: uuid.UUID | None = Field(
        default=None, foreign_key="schedules.id", ondelete="SET NULL"
    )
    starts_at: datetime = tz_datetime_field(index=True)
    ends_at: datetime = tz_datetime_field()
    capacity: int = 1
    booked_count: int = 0


class Appointment(SQLModel, table=True):
    __tablename__ = "appointments"

    id: uuid.UUID = id_field()
    slot_id: uuid.UUID = Field(foreign_key="slots.id", ondelete="RESTRICT", index=True)
    end_user_id: uuid.UUID = Field(foreign_key="end_users.id", ondelete="CASCADE", index=True)
    package_id: uuid.UUID | None = Field(
        default=None, foreign_key="packages.id", ondelete="SET NULL"
    )
    conversation_id: uuid.UUID | None = Field(
        default=None, foreign_key="conversations.id", ondelete="SET NULL"
    )
    add_on_ids: list[str] = Field(default_factory=list, sa_type=JSON)
    # Patient details at the time of booking (ID numbers masked).
    patient_details: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    created_by_account_id: uuid.UUID | None = Field(
        default=None, foreign_key="accounts.id", ondelete="SET NULL"
    )
    status: AppointmentStatus = Field(
        default=AppointmentStatus.pending,
        sa_type=pg_enum(AppointmentStatus, "appointment_status"),
    )
    notes: str | None = Field(default=None, sa_type=Text)
    created_at: datetime = created_at_field()
    updated_at: datetime = created_at_field()


class SlotHold(SQLModel, table=True):
    """Capacity reserved on a slot while the customer confirms (default 10 minutes).

    Creating a hold increments ``slots.booked_count``; confirming converts it into an
    appointment without a second increment; expiry or release gives the capacity back.
    """

    __tablename__ = "slot_holds"

    id: uuid.UUID = id_field()
    slot_id: uuid.UUID = Field(foreign_key="slots.id", ondelete="CASCADE", index=True)
    end_user_id: uuid.UUID = Field(foreign_key="end_users.id", ondelete="CASCADE", index=True)
    conversation_id: uuid.UUID | None = Field(
        default=None, foreign_key="conversations.id", ondelete="SET NULL"
    )
    package_id: uuid.UUID | None = Field(
        default=None, foreign_key="packages.id", ondelete="SET NULL"
    )
    add_on_ids: list[str] = Field(default_factory=list, sa_type=JSON)
    status: HoldStatus = Field(
        default=HoldStatus.active, sa_type=pg_enum(HoldStatus, "hold_status")
    )
    details_confirmed: bool = False  # the customer entered or confirmed their details
    add_ons_reviewed: bool = False  # suggested add-ons were accepted or declined
    expires_at: datetime = tz_datetime_field(index=True)
    appointment_id: uuid.UUID | None = Field(
        default=None, foreign_key="appointments.id", ondelete="SET NULL"
    )
    created_at: datetime = created_at_field()


class Closure(SQLModel, table=True):
    """Holiday, leave or blocked time: no slots are offered in it.

    Applies to one doctor (leave), one clinic, or everything when both are null."""

    __tablename__ = "closures"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", ondelete="CASCADE", index=True)
    clinic_id: uuid.UUID | None = Field(default=None, foreign_key="clinics.id", ondelete="CASCADE")
    doctor_id: uuid.UUID | None = Field(default=None, foreign_key="doctors.id", ondelete="CASCADE")
    start_date: date
    end_date: date
    reason: str = Field(max_length=200)
    created_at: datetime = created_at_field()
