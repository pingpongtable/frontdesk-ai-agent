import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Numeric
from sqlmodel import Field, SQLModel

from app.models._base import created_at_field, id_field


class UsageEvent(SQLModel, table=True):
    """One model call (chat completion, embedding, ...) and its cost."""

    __tablename__ = "usage_events"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", ondelete="CASCADE", index=True)
    conversation_id: uuid.UUID | None = Field(
        default=None, foreign_key="conversations.id", ondelete="SET NULL", index=True
    )
    message_id: uuid.UUID | None = Field(
        default=None, foreign_key="messages.id", ondelete="SET NULL"
    )
    kind: str = Field(max_length=50)  # chat | embedding | rerank | web
    model: str = Field(max_length=200)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: Decimal = Field(default=Decimal("0"), sa_type=Numeric(12, 6))
    created_at: datetime = created_at_field()
