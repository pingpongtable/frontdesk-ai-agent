"""FastAPI dependencies: database session, the workspace, and the current staff/widget user."""

import uuid
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

import jwt
from fastapi import Depends, Header, HTTPException, status
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import Account, AccountRole, EndUser, Workspace
from app.security import decode_token

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    return authorization[7:]


async def get_workspace(session: SessionDep) -> Workspace:
    ws = (await session.exec(select(Workspace))).first()
    if ws is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Run setup first: POST /api/setup")
    return ws


WorkspaceDep = Annotated[Workspace, Depends(get_workspace)]


async def current_account(
    session: SessionDep, authorization: Annotated[str | None, Header()] = None
) -> Account:
    try:
        payload = decode_token(_bearer(authorization), "staff")
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token") from exc
    account = await session.get(Account, uuid.UUID(payload["sub"]))
    if account is None or not account.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account disabled")
    return account


AccountDep = Annotated[Account, Depends(current_account)]


def require_role(
    *roles: AccountRole,
) -> Callable[[Account], Coroutine[Any, Any, Account]]:
    async def check(account: AccountDep) -> Account:
        if account.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed for your role")
        return account

    return check


AdminDep = Annotated[Account, Depends(require_role(AccountRole.owner, AccountRole.admin))]
OwnerDep = Annotated[Account, Depends(require_role(AccountRole.owner))]


async def current_end_user(
    session: SessionDep, authorization: Annotated[str | None, Header()] = None
) -> EndUser:
    try:
        payload = decode_token(_bearer(authorization), "widget")
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid widget session") from exc
    user = await session.get(EndUser, uuid.UUID(payload["sub"]))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown visitor")
    return user


EndUserDep = Annotated[EndUser, Depends(current_end_user)]
