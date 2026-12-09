"""Admin endpoints for configuration: agent, staff, catalogue, clinics and knowledge base."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status
from sqlmodel import col, select

from app.deps import AccountDep, AdminDep, SessionDep, WorkspaceDep
from app.models import (
    Account,
    AddOn,
    AgentConfig,
    Clinic,
    Closure,
    Doctor,
    Package,
    Schedule,
    Slot,
)
from app.routers.common import not_found
from app.routers.schemas import (
    AccountIn,
    AddOnIn,
    AddOnPatch,
    AgentConfigFull,
    ClinicIn,
    ClinicPatch,
    ClosureIn,
    DoctorIn,
    DoctorPatch,
    GenerateSlotsIn,
    PackageIn,
    PackagePatch,
    ScheduleIn,
    SchedulePatch,
)
from app.security import hash_password
from app.services import booking

router = APIRouter(prefix="/api", tags=["admin"])


# ------------------------------------------------------------ agent config


@router.get("/agent-config")
async def get_agent_config(_: AccountDep, ws: WorkspaceDep, session: SessionDep) -> AgentConfig:
    config = (
        await session.exec(select(AgentConfig).where(AgentConfig.workspace_id == ws.id))
    ).first()
    if config is None:
        raise not_found("Agent config")
    return config


@router.put("/agent-config")
async def put_agent_config(
    body: AgentConfigFull, _: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> AgentConfig:
    config = await get_agent_config(_, ws, session)
    data = body.model_dump(exclude_unset=True)
    if "icon" in data:
        config.icon_url = data.pop("icon")
    if "fallback_models" in data:
        data["fallback_models"] = [m for m in data["fallback_models"] if m and m.strip()]
    for field in ("starters", "allowed_domains"):
        if field in data and data[field] is not None:
            data[field] = [x.strip() for x in data[field] if x and x.strip()]
    for key, value in data.items():
        setattr(config, key, value)
    config.updated_at = booking.now()
    await session.commit()
    return config


# ------------------------------------------------------------ accounts


def account_out(a: Account) -> dict[str, Any]:
    return a.model_dump(exclude={"password_hash"})


@router.get("/accounts")
async def list_accounts(_: AdminDep, ws: WorkspaceDep, session: SessionDep) -> list[dict[str, Any]]:
    rows = (await session.exec(select(Account).where(Account.workspace_id == ws.id))).all()
    return [account_out(a) for a in rows]


@router.post("/accounts", status_code=status.HTTP_201_CREATED)
async def create_account(
    body: AccountIn, me: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> dict[str, Any]:
    if body.role.value == "owner" and me.role.value != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can add owners")
    email = body.email.lower()
    if (await session.exec(select(Account).where(Account.email == email))).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email exists")
    account = Account(
        workspace_id=ws.id,
        email=email,
        full_name=body.full_name,
        role=body.role,
        is_active=body.is_active,
        password_hash=hash_password(body.password),
    )
    session.add(account)
    await session.commit()
    return account_out(account)


# ------------------------------------------------------------ catalogue


@router.get("/packages")
async def list_packages(_: AccountDep, ws: WorkspaceDep, session: SessionDep) -> list[Package]:
    return list((await session.exec(select(Package).where(Package.workspace_id == ws.id))).all())


@router.post("/packages", status_code=status.HTTP_201_CREATED)
async def create_package(
    body: PackageIn, _: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> Package:
    pkg = Package(workspace_id=ws.id, **body.model_dump())
    session.add(pkg)
    await session.commit()
    return pkg


@router.patch("/packages/{package_id}")
async def update_package(
    package_id: uuid.UUID, body: PackagePatch, _: AdminDep, session: SessionDep
) -> Package:
    pkg = await session.get(Package, package_id)
    if pkg is None:
        raise not_found("Package")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(pkg, key, value)
    await session.commit()
    await session.refresh(pkg)
    return pkg


@router.get("/add-ons")
async def list_add_ons(_: AccountDep, ws: WorkspaceDep, session: SessionDep) -> list[AddOn]:
    return list((await session.exec(select(AddOn).where(AddOn.workspace_id == ws.id))).all())


@router.post("/add-ons", status_code=status.HTTP_201_CREATED)
async def create_add_on(body: AddOnIn, _: AdminDep, ws: WorkspaceDep, session: SessionDep) -> AddOn:
    add_on = AddOn(workspace_id=ws.id, **body.model_dump())
    session.add(add_on)
    await session.commit()
    return add_on


# ------------------------------------------------------------ clinics, doctors, schedules


@router.patch("/add-ons/{add_on_id}")
async def update_add_on(
    add_on_id: uuid.UUID, body: AddOnPatch, _: AdminDep, session: SessionDep
) -> AddOn:
    add_on = await session.get(AddOn, add_on_id)
    if add_on is None:
        raise not_found("Add-on")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(add_on, key, value)
    await session.commit()
    await session.refresh(add_on)
    return add_on


@router.get("/clinics")
async def list_clinics(_: AccountDep, ws: WorkspaceDep, session: SessionDep) -> list[Clinic]:
    return list((await session.exec(select(Clinic).where(Clinic.workspace_id == ws.id))).all())


@router.post("/clinics", status_code=status.HTTP_201_CREATED)
async def create_clinic(
    body: ClinicIn, _: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> Clinic:
    ZoneInfo(body.timezone)  # validates the zone name
    clinic = Clinic(workspace_id=ws.id, **body.model_dump())
    session.add(clinic)
    await session.commit()
    return clinic


@router.patch("/clinics/{clinic_id}")
async def update_clinic(
    clinic_id: uuid.UUID, body: ClinicPatch, _: AdminDep, session: SessionDep
) -> Clinic:
    clinic = await session.get(Clinic, clinic_id)
    if clinic is None:
        raise not_found("Clinic")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(clinic, key, value)
    await session.commit()
    return clinic


@router.get("/doctors")
async def list_doctors(_: AccountDep, session: SessionDep) -> list[Doctor]:
    return list((await session.exec(select(Doctor))).all())


@router.post("/doctors", status_code=status.HTTP_201_CREATED)
async def create_doctor(body: DoctorIn, _: AdminDep, session: SessionDep) -> Doctor:
    if await session.get(Clinic, body.clinic_id) is None:
        raise not_found("Clinic")
    doctor = Doctor(**body.model_dump())
    session.add(doctor)
    await session.commit()
    return doctor


@router.patch("/doctors/{doctor_id}")
async def update_doctor(
    doctor_id: uuid.UUID, body: DoctorPatch, _: AdminDep, session: SessionDep
) -> Doctor:
    doctor = await session.get(Doctor, doctor_id)
    if doctor is None:
        raise not_found("Doctor")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(doctor, key, value)
    await session.commit()
    return doctor


@router.get("/schedules")
async def list_schedules(_: AccountDep, session: SessionDep) -> list[Schedule]:
    return list((await session.exec(select(Schedule))).all())


@router.post("/schedules", status_code=status.HTTP_201_CREATED)
async def create_schedule(body: ScheduleIn, _: AdminDep, session: SessionDep) -> Schedule:
    if body.end_time <= body.start_time:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "end_time must be after start")
    if await session.get(Doctor, body.doctor_id) is None:
        raise not_found("Doctor")
    schedule = Schedule(**body.model_dump())
    session.add(schedule)
    await session.commit()
    return schedule


@router.patch("/schedules/{schedule_id}")
async def update_schedule(
    schedule_id: uuid.UUID, body: SchedulePatch, _: AdminDep, session: SessionDep
) -> Schedule:
    """Changes apply to slots generated from now on; existing slots keep their times."""
    schedule = await session.get(Schedule, schedule_id)
    if schedule is None:
        raise not_found("Schedule")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(schedule, key, value)
    if schedule.end_time <= schedule.start_time:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "end_time must be after start")
    await session.commit()
    return schedule


@router.delete("/schedules/{schedule_id}")
async def delete_schedule(
    schedule_id: uuid.UUID, _: AdminDep, session: SessionDep
) -> dict[str, int]:
    """Removes the weekly rule and its future empty slots; booked slots stay."""
    schedule = await session.get(Schedule, schedule_id)
    if schedule is None:
        raise not_found("Schedule")
    removed = 0
    for slot in (
        await session.exec(
            select(Slot).where(Slot.schedule_id == schedule.id, col(Slot.starts_at) > booking.now())
        )
    ).all():
        if slot.booked_count == 0:
            await session.delete(slot)
            removed += 1
        else:
            slot.schedule_id = None
    await session.delete(schedule)
    await session.commit()
    return {"slots_removed": removed}


@router.get("/closures")
async def list_closures(_: AccountDep, ws: WorkspaceDep, session: SessionDep) -> list[Closure]:
    return list(
        (
            await session.exec(
                select(Closure)
                .where(Closure.workspace_id == ws.id)
                .order_by(col(Closure.start_date))
            )
        ).all()
    )


@router.post("/closures", status_code=status.HTTP_201_CREATED)
async def create_closure(
    body: ClosureIn, _: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> dict[str, Any]:
    """Block dates (public holiday, clinic closure or a doctor's leave). Empty slots in the
    range are removed; slots that already have bookings are kept and reported."""
    if body.end_date < body.start_date:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "end_date is before start_date")
    closure = Closure(workspace_id=ws.id, **body.model_dump())
    session.add(closure)
    await session.flush()
    removed, kept = await booking.remove_open_slots(session, closure, ws.timezone)
    await session.commit()
    return {**closure.model_dump(mode="json"), "slots_removed": removed, "booked_slots_kept": kept}


@router.delete("/closures/{closure_id}")
async def delete_closure(
    closure_id: uuid.UUID, _: AdminDep, session: SessionDep
) -> dict[str, bool]:
    """Unblock dates. Run slot generation again to reopen them."""
    closure = await session.get(Closure, closure_id)
    if closure is None:
        raise not_found("Closure")
    await session.delete(closure)
    await session.commit()
    return {"deleted": True}


@router.post("/slots/generate")
async def generate_slots(
    body: GenerateSlotsIn, _: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> dict[str, int]:
    start = datetime.now(ZoneInfo(ws.timezone)).date() - timedelta(days=body.days_back)
    created = await booking.generate_slots(session, body.days + body.days_back, start=start)
    await session.commit()
    return {"created": created}


@router.get("/slots")
async def list_slots(
    _: AccountDep,
    ws: WorkspaceDep,
    session: SessionDep,
    date: str | None = None,
    days: int = 1,
    doctor_id: uuid.UUID | None = None,
    available_only: bool = False,
) -> list[dict[str, Any]]:
    """Slots for a local date (workspace timezone), including full ones unless filtered."""
    tz = ZoneInfo(ws.timezone)
    day = datetime.fromisoformat(date).date() if date else datetime.now(tz).date()
    start = datetime.combine(day, datetime.min.time(), tz).astimezone(UTC)
    views = await booking.list_slots(
        session,
        start,
        start + timedelta(days=days),
        doctor_id=doctor_id,
        only_available=available_only,
        limit=2000,
    )
    await session.commit()  # expired holds may have been released
    return [v.as_dict() for v in views]
