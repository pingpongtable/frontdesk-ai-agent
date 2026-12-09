import uuid

from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Ticket, TicketPriority


async def next_number(session: AsyncSession, workspace_id: uuid.UUID) -> int:
    current = (
        await session.exec(
            select(func.coalesce(func.max(Ticket.number), 1000)).where(
                Ticket.workspace_id == workspace_id
            )
        )
    ).one()
    return int(current) + 1


async def open_ticket(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    subject: str,
    summary: str | None = None,
    category: str = "complaint",
    priority: TicketPriority = TicketPriority.medium,
    conversation_id: uuid.UUID | None = None,
    end_user_id: uuid.UUID | None = None,
    appointment_id: uuid.UUID | None = None,
    assignee_id: uuid.UUID | None = None,
) -> Ticket:
    ticket = Ticket(
        workspace_id=workspace_id,
        number=await next_number(session, workspace_id),
        subject=subject[:300],
        summary=summary,
        category=category,
        priority=priority,
        conversation_id=conversation_id,
        end_user_id=end_user_id,
        appointment_id=appointment_id,
        assignee_id=assignee_id,
    )
    session.add(ticket)
    await session.flush()
    return ticket
