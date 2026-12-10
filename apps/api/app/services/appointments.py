"""Appointment rows with everything the admin needs to show them."""

import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import (
    Account,
    AddOn,
    Appointment,
    Clinic,
    Doctor,
    EndUser,
    Package,
    Slot,
)
from app.services.booking import aware


def reference(appt: Appointment) -> str:
    return "PH-" + str(appt.id).split("-")[0].upper()


async def appointment_rows(
    session: AsyncSession,
    *,
    end_user_id: uuid.UUID | None = None,
    status: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    doctor_id: uuid.UUID | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    query = (
        select(Appointment, Slot, Doctor, Clinic)
        .join(Slot, col(Appointment.slot_id) == col(Slot.id))
        .join(Doctor, col(Slot.doctor_id) == col(Doctor.id))
        .join(Clinic, col(Doctor.clinic_id) == col(Clinic.id))
        .order_by(col(Slot.starts_at))
    )
    if end_user_id:
        query = query.where(Appointment.end_user_id == end_user_id)
    if status:
        query = query.where(Appointment.status == status)
    if date_from:
        query = query.where(col(Slot.starts_at) >= date_from)
    if date_to:
        query = query.where(col(Slot.starts_at) < date_to)
    if doctor_id:
        query = query.where(Slot.doctor_id == doctor_id)
    rows = (await session.exec(query)).all()
    packages = {p.id: p for p in (await session.exec(select(Package))).all()}
    add_ons = {str(a.id): a for a in (await session.exec(select(AddOn))).all()}
    staff = {a.id: a.full_name for a in (await session.exec(select(Account))).all()}
    users = {u.id: u for u in (await session.exec(select(EndUser))).all()}
    out = []
    for appt, slot, doctor, clinic in rows:
        user = users[appt.end_user_id]
        pkg = packages.get(appt.package_id) if appt.package_id else None
        local = aware(slot.starts_at).astimezone(ZoneInfo(clinic.timezone))
        extras = [add_ons[a] for a in appt.add_on_ids if a in add_ons]
        total = (pkg.price if pkg else 0) + sum(a.price for a in extras)
        row: dict[str, Any] = {
            "id": str(appt.id),
            "reference": reference(appt),
            "status": appt.status.value,
            "starts_at": aware(slot.starts_at).isoformat(),
            "local_date": local.date().isoformat(),
            "local_time": local.strftime("%H:%M"),
            "slot_id": str(slot.id),
            "doctor": {"id": str(doctor.id), "name": doctor.name},
            "clinic": clinic.name,
            "customer": {
                "id": str(user.id),
                "name": user.name or "Visitor",
                "locale": user.locale,
                "country": user.country,
                "phone": user.phone,
                "email": user.email,
            },
            "package": {"id": str(pkg.id), "name": pkg.name} if pkg else None,
            "add_ons": [a.name for a in extras],
            "total": f"{pkg.currency if pkg else 'SGD'} {total:.2f}",
            "source": "chat" if appt.conversation_id else "staff",
            "conversation_id": str(appt.conversation_id) if appt.conversation_id else None,
            "created_by": staff.get(appt.created_by_account_id)
            if appt.created_by_account_id
            else None,
            "notes": appt.notes,
            "patient": appt.patient_details or None,
        }
        if q and q.lower() not in f"{row['reference']} {row['customer']['name']}".lower():
            continue
        out.append(row)
    return out
