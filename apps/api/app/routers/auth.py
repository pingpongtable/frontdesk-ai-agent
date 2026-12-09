from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.config import get_settings
from app.deps import AccountDep, SessionDep
from app.models import Account, AccountRole, AgentConfig, Workspace
from app.routers.schemas import LoginIn, SetupIn
from app.security import create_token, hash_password, verify_password

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/setup", status_code=status.HTTP_201_CREATED)
async def setup(body: SetupIn, session: SessionDep) -> dict[str, str]:
    """First-run setup: creates the workspace, its owner and a default agent config.
    Refused once a workspace exists (one business per install)."""
    if (await session.exec(select(Workspace))).first() is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This install is already set up")
    ws = Workspace(name=body.workspace.name, timezone=body.workspace.timezone)
    session.add(ws)
    await session.flush()
    owner = Account(
        workspace_id=ws.id,
        email=body.owner.email.lower(),
        full_name=body.owner.full_name,
        password_hash=hash_password(body.owner.password),
        role=AccountRole.owner,
    )
    settings = get_settings()
    session.add_all(
        [
            owner,
            AgentConfig(
                workspace_id=ws.id,
                primary_model=settings.default_primary_model,
                fallback_models=settings.default_fallback_models,
            ),
        ]
    )
    await session.commit()
    return {"workspace_id": str(ws.id), "account_id": str(owner.id)}


@router.post("/auth/login")
async def login(body: LoginIn, session: SessionDep) -> dict[str, str]:
    account = (
        await session.exec(select(Account).where(Account.email == body.email.lower()))
    ).first()
    if account is None or not verify_password(body.password, account.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect")
    if not account.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is disabled")
    from app.services.booking import now

    account.last_login_at = now()
    await session.commit()
    return {
        "access_token": create_token(account.id, "staff", role=account.role.value),
        "token_type": "bearer",
        "account_id": str(account.id),
        "role": account.role.value,
    }


@router.get("/auth/me")
async def me(account: AccountDep) -> dict[str, str]:
    return {
        "id": str(account.id),
        "email": account.email,
        "full_name": account.full_name,
        "role": account.role.value,
    }
