"""Usage and cost reports, budget status, and a demo usage-history generator."""

import random
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import Settings
from app.models import AgentConfig, Conversation, Message, MessageRole, UsageEvent
from app.services.usage import cost_usd


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def model_role(event_kind: str, model: str, config: AgentConfig | None) -> str:
    if event_kind == "embedding":
        return "embeddings"
    if event_kind in ("triage", "grounding"):
        return "decisions"
    if config and model == config.primary_model:
        return "primary"
    if config and model in config.fallback_models:
        return "fallback"
    return "other"


async def summary(
    session: AsyncSession, workspace_id: uuid.UUID, config: AgentConfig | None, days: int
) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(days=days)
    events = (
        await session.exec(
            select(UsageEvent).where(
                UsageEvent.workspace_id == workspace_id, col(UsageEvent.created_at) >= since
            )
        )
    ).all()
    start = month_start()

    def aware(dt: datetime) -> datetime:
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)

    month = [e for e in events if aware(e.created_at) >= start]
    tokens_month = sum(e.prompt_tokens + e.completion_tokens for e in month)
    # Only usage tied to a conversation counts towards the per-conversation average.
    chat_tokens = sum(e.prompt_tokens + e.completion_tokens for e in month if e.conversation_id)
    cost_month = sum((e.cost_usd for e in month), Decimal("0"))

    by_day: dict[date, dict[str, Any]] = {}
    for offset in range(days):
        d = (datetime.now(UTC) - timedelta(days=days - 1 - offset)).date()
        by_day[d] = {"date": d.isoformat(), "primary": 0, "fallback": 0, "other": 0, "cost": 0.0}
    by_model: dict[tuple[str, str], dict[str, Any]] = defaultdict(
        lambda: {"tokens_in": 0, "tokens_out": 0, "cost": Decimal("0"), "calls": 0}
    )
    by_conversation: dict[uuid.UUID, dict[str, Any]] = defaultdict(
        lambda: {"tokens": 0, "cost": Decimal("0")}
    )
    for e in events:
        role = model_role(e.kind, e.model, config)
        day = by_day.get(aware(e.created_at).date())
        tokens = e.prompt_tokens + e.completion_tokens
        if day is not None:
            bucket = role if role in ("primary", "fallback") else "other"
            day[bucket] += tokens
            day["cost"] += float(e.cost_usd)
        m = by_model[(e.model, role)]
        m["tokens_in"] += e.prompt_tokens
        m["tokens_out"] += e.completion_tokens
        m["cost"] += e.cost_usd
        m["calls"] += 1
        if e.conversation_id:
            c = by_conversation[e.conversation_id]
            c["tokens"] += tokens
            c["cost"] += e.cost_usd

    total_tokens = sum(m["tokens_in"] + m["tokens_out"] for m in by_model.values()) or 1
    models = sorted(
        (
            {
                "model": model,
                "role": role,
                "tokens_in": m["tokens_in"],
                "tokens_out": m["tokens_out"],
                "calls": m["calls"],
                "cost": f"{m['cost']:.4f}",
                "share": round((m["tokens_in"] + m["tokens_out"]) / total_tokens, 4),
            }
            for (model, role), m in by_model.items()
        ),
        key=lambda x: -(x["tokens_in"] + x["tokens_out"]),
    )
    top = sorted(by_conversation.items(), key=lambda kv: -kv[1]["tokens"])[:10]

    conversations = (
        await session.exec(
            select(func.count())
            .select_from(Conversation)
            .where(
                Conversation.workspace_id == workspace_id,
                col(Conversation.created_at) >= start,
            )
        )
    ).one()
    latency = (
        await session.exec(
            select(func.avg(Message.latency_ms)).where(
                Message.role == MessageRole.assistant,
                col(Message.created_at) >= since,
                col(Message.latency_ms).is_not(None),
            )
        )
    ).one()

    budget = config.monthly_token_budget if config else None
    percent = round(tokens_month / budget * 100, 1) if budget else None
    alert_at = config.alert_percent if config else 80
    return {
        "days": days,
        "month": {
            "tokens": tokens_month,
            "cost": f"{cost_month:.4f}",
            "conversations": int(conversations),
            "avg_tokens_per_conversation": (
                int(chat_tokens / conversations) if conversations else 0
            ),
            "avg_reply_seconds": round(float(latency) / 1000, 2) if latency else None,
        },
        "budget": {
            "monthly_tokens": budget,
            "used": tokens_month,
            "percent": percent,
            "alert_percent": alert_at,
            "alert": bool(percent is not None and percent >= alert_at),
            "exhausted": bool(percent is not None and percent >= 100),
        },
        "by_day": [{**d, "cost": round(d["cost"], 4)} for d in by_day.values()],
        "by_model": models,
        "top_conversations": [
            {"conversation_id": str(cid), "tokens": v["tokens"], "cost": f"{v['cost']:.4f}"}
            for cid, v in top
        ],
    }


def generate_history(
    settings: Settings, workspace_id: uuid.UUID, rules: dict[str, Any], today: date | None = None
) -> list[UsageEvent]:
    """Synthetic usage events for a demo install, following evals/seed/usage.yaml."""
    rng = random.Random(rules.get("seed", 42))
    today = today or datetime.now(UTC).date()
    models = rules["models"]
    weights = [m["share"] for m in models]
    events: list[UsageEvent] = []
    for back in range(int(rules.get("days", 30)), 0, -1):
        day = today - timedelta(days=back)
        lo, hi = rules["weekend_chats"] if day.weekday() >= 5 else rules["weekday_chats"]
        for _ in range(rng.randint(lo, hi)):
            for _turn in range(rng.randint(*rules["turns_per_chat"])):
                m = rng.choices(models, weights)[0]
                tin = rng.randint(*m["prompt_tokens"])
                tout = rng.randint(*m["completion_tokens"])
                at = datetime(
                    day.year, day.month, day.day, rng.randint(0, 23), rng.randint(0, 59), tzinfo=UTC
                )
                price = (m.get("usd_per_mtok_in"), m.get("usd_per_mtok_out"))
                cost = (
                    Decimal(str(round((tin * price[0] + tout * price[1]) / 1e6, 6)))
                    if price[0] is not None
                    else cost_usd(settings, m["name"], tin, tout)
                )
                events.append(
                    UsageEvent(
                        workspace_id=workspace_id, kind="chat", model=m["name"],
                        prompt_tokens=tin, completion_tokens=tout, cost_usd=cost, created_at=at,
                    )
                )  # fmt: skip
        emb = rules.get("embeddings")
        if emb:
            tokens = rng.randint(*emb["per_day_tokens"])
            events.append(
                UsageEvent(
                    workspace_id=workspace_id, kind="embedding", model=emb["model"],
                    prompt_tokens=tokens, completion_tokens=0,
                    cost_usd=Decimal(str(round(tokens * emb["usd_per_mtok"] / 1e6, 6))),
                    created_at=datetime(day.year, day.month, day.day, 3, 0, tzinfo=UTC),
                )
            )  # fmt: skip
    return events
