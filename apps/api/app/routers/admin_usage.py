from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import select

from app.deps import AccountDep, OwnerDep, SessionDep, WorkspaceDep
from app.models import AgentConfig
from app.routers.schemas import UsageImportIn
from app.services import usage_report

router = APIRouter(prefix="/api/usage", tags=["usage"])


@router.get("/summary")
async def usage_summary(
    _: AccountDep, ws: WorkspaceDep, session: SessionDep, days: int = 30
) -> dict[str, Any]:
    """Tokens and cost by day, model and conversation; budget used and alerts."""
    config = (
        await session.exec(select(AgentConfig).where(AgentConfig.workspace_id == ws.id))
    ).first()
    return await usage_report.summary(session, ws.id, config, min(max(days, 1), 366))


@router.post("/import", status_code=status.HTTP_201_CREATED)
async def import_history(
    body: UsageImportIn, request: Request, _: OwnerDep, ws: WorkspaceDep, session: SessionDep
) -> dict[str, int]:
    """Demo only: fill usage history from generation rules (evals/seed/usage.yaml).
    Refused when APP_ENV is production, so real usage is never mixed with synthetic data."""
    settings = request.app.state.chat_engine.settings
    if settings.app_env == "production":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Usage import is disabled in production")
    try:
        events = usage_report.generate_history(settings, ws.id, body.rules)
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Bad rules: {exc}") from exc
    session.add_all(events)
    await session.commit()
    return {"imported": len(events)}
