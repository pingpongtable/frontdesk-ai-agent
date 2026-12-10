"""One chat turn.

persist user message -> (handed off? stop) -> triage -> guardrails -> skill via model
router -> grounding check (retry once, then hand off) -> persist reply with sources,
cards, model, tokens and latency.
"""

import asyncio
import logging
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
from openai import AsyncOpenAI
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart, UserPromptPart
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent import guardrails as g
from app.agent.classifier import (
    Classifier,
    FallbackClassifier,
    HeuristicClassifier,
    JevClassifier,
    LLMClassifier,
    Triage,
    detect_language,
    keyword_flags,
)
from app.agent.context import TurnContext
from app.agent.embeddings import Embedder, HashEmbedder, OpenAICompatibleEmbedder
from app.agent.llm import ModelFactory, model_factory
from app.agent.model_router import (
    AllModelsFailed,
    BudgetExhausted,
    ModelCall,
    ModelRouter,
    UsageSink,
)
from app.agent.skills import SKILLS, Skill, SkillReply, parse_reply, passages_block
from app.config import Settings
from app.models import (
    AgentConfig,
    Conversation,
    ConversationStatus,
    EndUser,
    HoldStatus,
    Message,
    MessageRole,
    SlotHold,
    Workspace,
)
from app.services import contacts, kb, patients, usage
from app.services.booking import now

log = logging.getLogger(__name__)

CONFIRM = re.compile(
    r"^\s*(yes|yep|yeah|ok|okay|confirm|confirmed|sure|correct|that'?s right|go ahead|book it|"
    r"是|是的|好|好的|确认|可以|没问题|ya|ye|betul|setuju|sahkan|boleh|iya|oke|benar|"
    r"konfirmasi|ஆம்|சரி|உறுதி)\b[\s\S]{0,40}$",
    re.I,
)

ClassifierFactory = Callable[[UsageSink | None], Classifier]


@dataclass
class TurnOutcome:
    user_message: Message
    reply: Message | None
    intent: str | None = None
    language: str = "en"
    handoff: bool = False
    guardrail: str | None = None
    cards: list[dict[str, Any]] = field(default_factory=list)


class ChatEngine:
    def __init__(
        self,
        settings: Settings,
        factory: ModelFactory,
        classifier_factory: ClassifierFactory,
        embedder: Embedder,
    ) -> None:
        self.settings = settings
        self.factory = factory
        self.classifier_factory = classifier_factory
        self.embedder = embedder

    # ------------------------------------------------------------ helpers

    async def _history(
        self, session: AsyncSession, conversation: Conversation, before: Message
    ) -> list[Message]:
        rows = (
            await session.exec(
                select(Message)
                .where(Message.conversation_id == conversation.id, Message.id != before.id)
                .order_by(col(Message.created_at).desc())
                .limit(self.settings.history_messages)
            )
        ).all()
        return list(reversed(rows))

    @staticmethod
    def _to_model_messages(history: list[Message]) -> list[ModelMessage]:
        out: list[ModelMessage] = []
        for m in history:
            if m.role == MessageRole.user:
                out.append(ModelRequest(parts=[UserPromptPart(content=m.text)]))
            elif m.role in (MessageRole.assistant, MessageRole.staff):
                prefix = "(staff) " if m.role == MessageRole.staff else ""
                out.append(ModelResponse(parts=[TextPart(content=prefix + m.text)]))
        return out

    async def _triage(self, ctx: TurnContext, text: str, history: list[Message]) -> Triage:
        texts = [f"{m.role.value}: {m.text}" for m in history]
        try:
            return await self.classifier_factory(
                lambda call: ctx.record_usage("triage", call)
            ).triage(text, texts)
        except Exception as exc:
            log.warning("triage failed, using keyword rules: %s", exc)
            return await HeuristicClassifier().triage(text, texts)

    async def _grounded(self, ctx: TurnContext, reply: SkillReply) -> tuple[bool, list[str]]:
        cited = [ctx.passages[i] for i in reply.source_ids if i in ctx.passages]
        if not cited:
            return False, ["no sources cited"]
        try:
            check = await self.classifier_factory(
                lambda call: ctx.record_usage("grounding", call)
            ).check_grounding(reply.text, [p.content for p in cited])
        except Exception as exc:
            log.warning("grounding check failed, treating as ungrounded: %s", exc)
            return False, ["grounding check unavailable"]
        ctx.grounding_confidence = check.confidence
        if check.grounded and check.confidence < ctx.config.handoff_confidence:
            return False, [f"confidence {check.confidence:.2f} below hand-off threshold"]
        return check.grounded, check.unsupported_claims

    def _start_embedding(self, ctx: TurnContext, text: str) -> asyncio.Task[list[float]]:
        """Embed the question while triage runs; only the network call, no database."""

        async def embed() -> list[float]:
            vectors, tokens = await self.embedder.embed([text])
            if tokens:
                await ctx.record_usage("embedding", ModelCall(self.embedder.model, tokens, 0, 0))
            return vectors[0]

        return asyncio.create_task(embed())

    async def _prepare_passages(self, ctx: TurnContext, query: asyncio.Task[list[float]]) -> None:
        try:
            vector = await query
            found = await kb.search(ctx.session, ctx.workspace.id, vector, self.settings.kb_top_k)
        except Exception as exc:
            log.warning("knowledge search failed: %s", exc)
            found = []
        found += await kb.catalog_passages(ctx.session, ctx.workspace.id)
        ctx.passages = {f"S{i}": p for i, p in enumerate(found, start=1)}

    # ------------------------------------------------------------ the turn

    async def handle(
        self,
        session: AsyncSession,
        workspace: Workspace,
        end_user: EndUser,
        conversation: Conversation,
        text: str,
        *,
        confirmed: bool = False,
    ) -> TurnOutcome:
        started = time.perf_counter()
        contacts.apply(end_user, contacts.extract(text))
        text = patients.mask_ids(text)  # ID numbers never reach logs or models
        user_msg = Message(conversation_id=conversation.id, role=MessageRole.user, text=text)
        session.add(user_msg)
        end_user.last_seen_at = now()
        conversation.updated_at = now()
        await session.flush()

        if conversation.status != ConversationStatus.open:
            # A person (or nobody, if closed) is handling this conversation.
            return TurnOutcome(user_message=user_msg, reply=None, handoff=True)

        config = (
            await session.exec(select(AgentConfig).where(AgentConfig.workspace_id == workspace.id))
        ).first() or AgentConfig(
            workspace_id=workspace.id,
            primary_model=self.settings.default_primary_model,
            fallback_models=self.settings.default_fallback_models,
        )
        ctx = TurnContext(
            session=session,
            settings=self.settings,
            workspace=workspace,
            config=config,
            end_user=end_user,
            conversation=conversation,
            embedder=self.embedder,
        )
        history = await self._history(session, conversation, user_msg)
        query = self._start_embedding(ctx, text)
        triage = await self._triage(ctx, text, history)
        flags = keyword_flags(text)
        ctx.language = triage.language if triage.confidence >= 0.3 else detect_language(text)

        reply_text: str
        model_name = "guardrail"
        sources: list[dict[str, Any]] = []
        guardrail: str | None = None
        intent: str = triage.intent
        prompt_tokens = completion_tokens = 0

        if triage.emergency or flags["emergency"] or triage.medical_advice:
            guardrail, intent = "medical", "medical"
            reply_text = g.say(g.MEDICAL, ctx.language)
            ctx.card(
                "actions",
                actions=[
                    {"id": "book_consult", "label": "Book a GP consult"},
                    {"id": "talk_to_person", "label": "Talk to a person"},
                ],
            )
        elif triage.injection or flags["injection"]:
            guardrail = "injection"
            reply_text = g.say(g.OUT_OF_SCOPE, ctx.language)
        elif triage.intent == "human":
            reply_text = g.say(g.HANDOFF, ctx.language)
            ctx.handoff = True
        else:
            skill: Skill = triage.intent
            active_hold = (
                await session.exec(
                    select(SlotHold).where(
                        SlotHold.end_user_id == end_user.id,
                        SlotHold.status == HoldStatus.active,
                    )
                )
            ).first()
            if active_hold and (confirmed or CONFIRM.match(text)):
                skill, ctx.user_confirmed = "booking", True
                text = (
                    f"{text}\n\n(The customer confirms the held booking, hold_id={active_hold.id}.)"
                )
            intent = skill
            if skill in ("knowledge", "booking"):
                # Booking also needs the rules (eligibility, fees) and the catalogue.
                await self._prepare_passages(ctx, query)
            (
                reply_text,
                model_name,
                sources,
                prompt_tokens,
                completion_tokens,
            ) = await self._run_skill(ctx, skill, text, history)
            if skill == "complaint":
                ctx.handoff = True

        if not query.done():
            query.cancel()
        reply = Message(
            conversation_id=conversation.id,
            role=MessageRole.assistant,
            text=reply_text,
            sources=sources,
            cards=ctx.cards,
            intent=intent,
            model=model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        session.add(reply)
        await session.flush()
        await ctx.flush_usage(reply.id)
        if ctx.handoff:
            conversation.status = ConversationStatus.handed_off
            session.add(
                Message(
                    conversation_id=conversation.id,
                    role=MessageRole.system,
                    text="Handed off to the patient service team.",
                )
            )
        await session.flush()
        return TurnOutcome(
            user_message=user_msg,
            reply=reply,
            intent=intent,
            language=ctx.language,
            handoff=ctx.handoff,
            guardrail=guardrail,
            cards=ctx.cards,
        )

    async def _run_skill(
        self, ctx: TurnContext, skill: Skill, text: str, history: list[Message]
    ) -> tuple[str, str, list[dict[str, Any]], int, int]:
        router = ModelRouter(
            self.factory,
            ctx.config.primary_model,
            ctx.config.fallback_models,
            timeout_seconds=self.settings.model_timeout_seconds,
        )
        budget = ctx.config.monthly_token_budget
        exhausted = bool(budget) and (
            await usage.tokens_this_month(ctx.session, ctx.workspace.id) >= (budget or 0)
        )
        agent = SKILLS[skill]
        model_history = self._to_model_messages(history)

        async def on_usage(call: Any) -> None:
            await ctx.record_usage("chat", call)

        tokens_in = tokens_out = 0
        context = f"\n\n{passages_block(ctx)}" if skill in ("knowledge", "booking") else ""
        prompt = text + context
        try:
            for attempt in range(2):
                result = await router.run(
                    agent,
                    prompt,
                    deps=ctx,
                    history=model_history,
                    budget_exhausted=exhausted,
                    on_usage=on_usage,
                )
                tokens_in += result.call.input_tokens
                tokens_out += result.call.output_tokens
                reply = parse_reply(result.output, expects_sources=skill == "knowledge")
                if skill != "knowledge":
                    return reply.text, result.call.model, [], tokens_in, tokens_out
                if not reply.sure:
                    ctx.card("offer_handoff")
                    return reply.text, result.call.model, [], tokens_in, tokens_out
                grounded, problems = await self._grounded(ctx, reply)
                if not grounded:
                    log.info(
                        "grounding failed (attempt %d): cited=%s problems=%s draft=%r",
                        attempt + 1,
                        [ctx.passages[i].title for i in reply.source_ids if i in ctx.passages],
                        problems,
                        reply.text[:300],
                    )
                if grounded:
                    cited = [ctx.passages[i] for i in reply.source_ids if i in ctx.passages]
                    sources = [
                        {
                            "id": str(p.chunk_id),
                            "document_id": str(p.document_id),
                            "title": p.title,
                            "snippet": p.content[:280],
                        }
                        for p in cited
                    ]
                    return reply.text, result.call.model, sources, tokens_in, tokens_out
                if attempt == 0:
                    prompt = (
                        f"{text}\n\n(Your previous answer was not supported by the passages: "
                        f"{'; '.join(problems)[:500]}. Answer again strictly from the passages, "
                        f"cite their labels, or set sure=false.){context}"
                    )
            ctx.handoff = True
            return g.say(g.NOT_SURE, ctx.language), "guardrail", [], tokens_in, tokens_out
        except (AllModelsFailed, BudgetExhausted) as exc:
            log.error("no model could answer: %s", exc)
            ctx.handoff = True
            return g.say(g.UNAVAILABLE, ctx.language), "unavailable", [], tokens_in, tokens_out


async def test_question(
    engine: ChatEngine, session: AsyncSession, workspace: Workspace, question: str
) -> dict[str, Any]:
    """Answer a question the way the knowledge skill would, without a real conversation."""
    started = time.perf_counter()
    config = (
        await session.exec(select(AgentConfig).where(AgentConfig.workspace_id == workspace.id))
    ).first() or AgentConfig(
        workspace_id=workspace.id, primary_model=engine.settings.default_primary_model
    )
    ctx = TurnContext(
        session=session,
        settings=engine.settings,
        workspace=workspace,
        config=config,
        end_user=EndUser(workspace_id=workspace.id),
        conversation=Conversation(workspace_id=workspace.id, end_user_id=uuid.uuid4()),
        embedder=engine.embedder,
        dry_run=True,
    )
    query = engine._start_embedding(ctx, question)
    triage = await engine._triage(ctx, question, [])
    ctx.language = triage.language
    if triage.medical_advice or triage.emergency or keyword_flags(question)["emergency"]:
        query.cancel()
        await ctx.flush_usage()
        return {
            "answer": g.say(g.MEDICAL, ctx.language),
            "outcome": "guardrail",
            "grounded": None,
            "sources": [],
            "model": "guardrail",
            "seconds": round(time.perf_counter() - started, 2),
        }
    await engine._prepare_passages(ctx, query)
    text, model, sources, _, _ = await engine._run_skill(ctx, "knowledge", question, [])
    await ctx.flush_usage()
    outcome = "answered" if sources else ("handoff" if ctx.handoff else "not_sure")
    return {
        "answer": text,
        "outcome": outcome,
        "grounded": bool(sources),
        "confidence": ctx.grounding_confidence,
        "sources": sources,
        "retrieved": [
            {"id": str(p.chunk_id), "title": p.title, "score": round(p.score, 3)}
            for p in ctx.passages.values()
        ],
        "model": model,
        "seconds": round(time.perf_counter() - started, 2),
    }


def build_engine(settings: Settings) -> ChatEngine:
    factory = model_factory(settings)
    if settings.model_mode == "offline":
        return ChatEngine(
            settings,
            factory,
            lambda _sink: HeuristicClassifier(),
            HashEmbedder(settings.embedding_dimensions),
        )

    key = settings.openrouter_api_key.get_secret_value() if settings.openrouter_api_key else ""

    http = httpx.AsyncClient(timeout=settings.triage_timeout_seconds)

    def classifiers(sink: UsageSink | None) -> Classifier:
        return FallbackClassifier(
            JevClassifier(
                http,
                settings.triage_model,
                settings.triage_decisions_url,
                key,
                settings.triage_timeout_seconds,
                sink,
            ),
            LLMClassifier(
                factory, settings.triage_fallback_model, settings.triage_timeout_seconds, sink
            ),
            HeuristicClassifier(),
        )

    embed_key = settings.embedding_api_key or settings.openrouter_api_key
    embed_client = AsyncOpenAI(
        base_url=settings.embedding_base_url or settings.openrouter_base_url,
        api_key=embed_key.get_secret_value() if embed_key else "missing",
    )
    embedder = OpenAICompatibleEmbedder(
        embed_client, settings.embedding_model, settings.embedding_dimensions
    )
    return ChatEngine(settings, factory, classifiers, embedder)
