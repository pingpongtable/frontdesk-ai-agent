import uuid

from pydantic_ai.models.test import TestModel

from app.agent.deps import AgentDeps
from app.agent.model_router import ModelRouter
from app.agent.pipeline import run_turn
from app.config import Settings


async def test_run_turn_with_test_model() -> None:
    deps = AgentDeps(workspace_id=uuid.uuid4(), bot_name="Ava")
    result = await run_turn(TestModel(), deps, "What packages do you offer?")
    assert isinstance(result.text, str)
    assert result.latency_ms >= 0


def test_router_builds_fallback_chain() -> None:
    from pydantic_ai.models.fallback import FallbackModel

    settings = Settings(openrouter_api_key="test-not-a-real-key")  # type: ignore[arg-type]
    model = ModelRouter(settings).model_for("openai/gpt-4o-mini", ["anthropic/claude-haiku"])
    assert isinstance(model, FallbackModel)
