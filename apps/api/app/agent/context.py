import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.classifier import Language
from app.agent.embeddings import Embedder
from app.agent.model_router import ModelCall
from app.config import Settings
from app.models import AgentConfig, Conversation, EndUser, Ticket, UsageEvent, Workspace
from app.services import usage
from app.services.kb import Passage

LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "zh": "Simplified Chinese (中文)",
    "ms": "Bahasa Melayu",
    "ta": "Tamil (தமிழ்)",
    "id": "Bahasa Indonesia",
}


@dataclass
class TurnContext:
    """Everything a skill's tools may touch during one turn."""

    session: AsyncSession
    settings: Settings
    workspace: Workspace
    config: AgentConfig
    end_user: EndUser
    conversation: Conversation
    embedder: Embedder
    language: Language = "en"
    user_confirmed: bool = False
    passages: dict[str, Passage] = field(default_factory=dict)
    cards: list[dict[str, Any]] = field(default_factory=list)
    ticket: Ticket | None = None
    handoff: bool = False
    # Model calls are collected during the turn and written once at the end, so calls that
    # run in parallel (triage and retrieval) never share the session at the same time.
    pending_usage: list[tuple[str, ModelCall]] = field(default_factory=list)
    usage_events: list[UsageEvent] = field(default_factory=list)
    # A dry run from the admin "test a question" screen: nothing is tied to a conversation.
    dry_run: bool = False
    grounding_confidence: float | None = None

    @property
    def language_name(self) -> str:
        return LANGUAGE_NAMES.get(self.language, "English")

    async def record_usage(self, kind: str, call: ModelCall) -> None:
        self.pending_usage.append((kind, call))

    async def flush_usage(self, message_id: uuid.UUID | None = None) -> None:
        for kind, call in self.pending_usage:
            event = await usage.record(
                self.session,
                self.settings,
                self.workspace.id,
                kind,
                call,
                conversation_id=None if self.dry_run else self.conversation.id,
                message_id=message_id,
            )
            self.usage_events.append(event)
        self.pending_usage.clear()

    def card(self, kind: str, **data: Any) -> None:
        self.cards = [c for c in self.cards if c["type"] != kind]
        self.cards.append({"type": kind, **data})
