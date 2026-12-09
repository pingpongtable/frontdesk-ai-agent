import uuid
from datetime import datetime

from sqlalchemy import JSON, Text
from sqlmodel import Field, SQLModel

from app.models._base import created_at_field, id_field, pg_enum, tz_datetime_field
from app.models.enums import AccountRole


class Workspace(SQLModel, table=True):
    """The single business this install serves."""

    __tablename__ = "workspace"

    id: uuid.UUID = id_field()
    name: str = Field(max_length=200)
    timezone: str = Field(default="UTC", max_length=64)
    created_at: datetime = created_at_field()


class Account(SQLModel, table=True):
    """Staff login."""

    __tablename__ = "accounts"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", ondelete="CASCADE", index=True)
    email: str = Field(max_length=320, unique=True, index=True)
    full_name: str = Field(max_length=200)
    password_hash: str = Field(max_length=255)
    role: AccountRole = Field(
        default=AccountRole.agent, sa_type=pg_enum(AccountRole, "account_role")
    )
    is_active: bool = True
    created_at: datetime = created_at_field()
    last_login_at: datetime | None = tz_datetime_field(default=None)


class AgentConfig(SQLModel, table=True):
    """Bot persona and model settings (one row per workspace)."""

    __tablename__ = "agent_config"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(
        foreign_key="workspace.id", ondelete="CASCADE", unique=True, index=True
    )
    bot_name: str = Field(default="Assistant", max_length=100)
    icon_url: str | None = Field(default=None, max_length=1000)
    tone: str = Field(default="friendly and concise", max_length=500)
    greeting: str = Field(default="Hi! How can I help you today?", max_length=1000)
    allow_web: bool = False
    primary_model: str = Field(max_length=200)
    fallback_models: list[str] = Field(default_factory=list, sa_type=JSON)
    monthly_token_budget: int | None = None
    alert_percent: int = 80
    starters: list[str] = Field(default_factory=list, sa_type=JSON)
    extra_instructions: str | None = Field(default=None, sa_type=Text)
    allowed_domains: list[str] = Field(default_factory=list, sa_type=JSON)
    # Below this classifier confidence an answer is treated as unsupported and handed off.
    handoff_confidence: float = 0.5
    updated_at: datetime = created_at_field()
