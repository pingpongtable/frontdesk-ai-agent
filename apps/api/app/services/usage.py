import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.model_router import ModelCall
from app.config import Settings
from app.models import UsageEvent


def cost_usd(settings: Settings, model: str, input_tokens: int, output_tokens: int) -> Decimal:
    price_in, price_out = settings.model_prices.get(model, (0.0, 0.0))
    cost = (input_tokens * price_in + output_tokens * price_out) / 1_000_000
    return Decimal(str(round(cost, 6)))


async def record(
    session: AsyncSession,
    settings: Settings,
    workspace_id: uuid.UUID,
    kind: str,
    call: ModelCall,
    conversation_id: uuid.UUID | None = None,
    message_id: uuid.UUID | None = None,
) -> UsageEvent:
    event = UsageEvent(
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        message_id=message_id,
        kind=kind,
        model=call.model,
        prompt_tokens=call.input_tokens,
        completion_tokens=call.output_tokens,
        cost_usd=cost_usd(settings, call.model, call.input_tokens, call.output_tokens),
    )
    session.add(event)
    await session.flush()
    return event


async def tokens_this_month(session: AsyncSession, workspace_id: uuid.UUID) -> int:
    start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = (
        await session.exec(
            select(
                func.coalesce(func.sum(UsageEvent.prompt_tokens + UsageEvent.completion_tokens), 0)
            ).where(UsageEvent.workspace_id == workspace_id, UsageEvent.created_at >= start)
        )
    ).one()
    return int(total)
