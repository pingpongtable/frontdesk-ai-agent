"""One chat turn: build instructions from the agent config, route to a model, run skills,
and return the answer with usage numbers for the messages and usage_events tables."""

import time
from dataclasses import dataclass

from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model

from app.agent.deps import AgentDeps
from app.agent.skills import SKILLS

agent: Agent[AgentDeps, str] = Agent(deps_type=AgentDeps, tools=SKILLS)


@agent.instructions
def base_instructions(ctx: RunContext[AgentDeps]) -> str:
    d = ctx.deps
    lines = [
        f"You are {d.bot_name}, the customer-service assistant for this business.",
        f"Tone: {d.tone}.",
        "Answer from the knowledge base and tools; if you are not sure, say so and offer to "
        "hand over to a staff member. Never invent prices, availability or medical advice.",
        "Reply in the language the customer writes in.",
    ]
    if not d.allow_web:
        lines.append("Do not use information from outside the knowledge base.")
    return "\n".join(lines)


@dataclass
class TurnResult:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int


async def run_turn(model: Model, deps: AgentDeps, user_text: str) -> TurnResult:
    # TODO: load conversation history as message_history, persist messages and usage.
    started = time.perf_counter()
    result = await agent.run(user_text, model=model, deps=deps)
    usage = result.usage
    return TurnResult(
        text=result.output,
        model=model.model_name,
        prompt_tokens=usage.input_tokens or 0,
        completion_tokens=usage.output_tokens or 0,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
