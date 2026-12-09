import uuid
from dataclasses import dataclass, field


@dataclass
class AgentDeps:
    """Per-run context handed to instructions and skills."""

    workspace_id: uuid.UUID
    conversation_id: uuid.UUID | None = None
    bot_name: str = "Assistant"
    tone: str = "friendly and concise"
    allow_web: bool = False
    locale: str | None = None
    extra: dict[str, str] = field(default_factory=dict)
