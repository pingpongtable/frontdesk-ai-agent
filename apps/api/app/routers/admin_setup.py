"""Admin endpoints for configuration: agent, staff, catalogue, clinics and knowledge base."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import col, select

from app.agent.model_router import ModelCall
from app.deps import AccountDep, AdminDep, SessionDep, WorkspaceDep
from app.models import (
    Account,
    AddOn,
    AgentConfig,
    Clinic,
    Doctor,
    KbDocument,
    Package,
    Schedule,
)
from app.routers.common import not_found
from app.routers.schemas import (
    AccountIn,
    AddOnIn,
    AgentConfigIn,
    ClinicIn,
    DoctorIn,
    GenerateSlotsIn,
    KbDocumentIn,
    PackageIn,
    ScheduleIn,
)
from app.security import hash_password
from app.services import booking, kb, usage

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
    body: AgentConfigIn, _: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> AgentConfig:
    config = await get_agent_config(_, ws, session)
    data = body.model_dump(exclude_unset=True)
    if "icon" in data:
        config.icon_url = data.pop("icon")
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
    package_id: uuid.UUID, body: dict[str, Any], _: AdminDep, session: SessionDep
) -> Package:
    pkg = await session.get(Package, package_id)
    if pkg is None:
        raise not_found("Package")
    merged = PackageIn.model_validate({**pkg.model_dump(), **body})
    for key, value in merged.model_dump().items():
        setattr(pkg, key, value)
    await session.commit()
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


# ------------------------------------------------------------ knowledge base


@router.get("/kb/documents")
async def list_documents(_: AccountDep, ws: WorkspaceDep, session: SessionDep) -> list[KbDocument]:
    return list(
        (
            await session.exec(
                select(KbDocument)
                .where(KbDocument.workspace_id == ws.id)
                .order_by(col(KbDocument.created_at).desc())
            )
        ).all()
    )


@router.post("/kb/documents", status_code=status.HTTP_201_CREATED)
async def create_document(
    body: KbDocumentIn, request: Request, _: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> KbDocument:
    """Add a text document and ingest it now (chunk + embed)."""
    engine = request.app.state.chat_engine
    doc = KbDocument(
        workspace_id=ws.id,
        title=body.title,
        source_type=body.source_type,
        source_uri=body.source_uri,
    )
    session.add(doc)
    await session.flush()
    tokens = await kb.ingest_text(
        session, engine.embedder, doc, body.content, engine.settings.kb_chunk_chars
    )
    if tokens:
        await usage.record(
            session,
            engine.settings,
            ws.id,
            "embedding",
            ModelCall(engine.embedder.model, tokens, 0, 0),
        )
    await session.commit()
    return doc
