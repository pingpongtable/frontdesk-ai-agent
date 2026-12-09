import asyncio

import pytest
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.agent.model_router import (
    AllModelsFailed,
    BudgetExhausted,
    ModelCall,
    ModelRouter,
)


def answer(text: str) -> FunctionModel:
    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[TextPart(text)])

    return FunctionModel(fn)


def failing(status: int) -> FunctionModel:
    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError(status, "x")

    return FunctionModel(fn)


def slow() -> FunctionModel:
    async def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        await asyncio.sleep(5)
        return ModelResponse(parts=[TextPart("late")])

    return FunctionModel(fn)


def factory(models: dict[str, Model]):  # noqa: ANN201
    calls: list[str] = []

    def build(name: str) -> Model:
        calls.append(name)
        return models[name]

    build.calls = calls  # type: ignore[attr-defined]
    return build


AGENT: Agent[None, str] = Agent()


async def test_uses_primary_when_healthy() -> None:
    f = factory({"p": answer("from primary"), "f": answer("from fallback")})
    usage: list[ModelCall] = []

    async def sink(call: ModelCall) -> None:
        usage.append(call)

    result = await ModelRouter(f, "p", ["f"]).run(AGENT, "hi", deps=None, on_usage=sink)
    assert result.output == "from primary"
    assert result.attempts == ["p"]
    assert [u.model for u in usage] == ["p"]
    assert usage[0].input_tokens > 0


@pytest.mark.parametrize("status", [429, 500, 503])
async def test_falls_back_on_rate_limit_and_errors(status: int) -> None:
    f = factory({"p": failing(status), "f": answer("from fallback")})
    result = await ModelRouter(f, "p", ["f"]).run(AGENT, "hi", deps=None)
    assert result.output == "from fallback"
    assert result.attempts == ["p", "f"]


async def test_falls_back_on_timeout() -> None:
    f = factory({"p": slow(), "f": answer("quick")})
    result = await ModelRouter(f, "p", ["f"], timeout_seconds=0.2).run(AGENT, "hi", deps=None)
    assert result.output == "quick"


async def test_budget_exhausted_skips_primary() -> None:
    f = factory({"p": answer("primary"), "f": answer("fallback")})
    result = await ModelRouter(f, "p", ["f"]).run(AGENT, "hi", deps=None, budget_exhausted=True)
    assert result.output == "fallback"
    assert f.calls == ["f"]  # type: ignore[attr-defined]


async def test_budget_exhausted_without_fallback_raises() -> None:
    with pytest.raises(BudgetExhausted):
        await ModelRouter(factory({}), "p", []).run(AGENT, "hi", deps=None, budget_exhausted=True)


async def test_all_failing_raises_with_each_error() -> None:
    f = factory({"p": failing(429), "f": failing(500)})
    with pytest.raises(AllModelsFailed) as info:
        await ModelRouter(f, "p", ["f"]).run(AGENT, "hi", deps=None)
    assert set(info.value.errors) == {"p", "f"}


def test_primary_is_not_repeated_in_fallbacks() -> None:
    assert ModelRouter(factory({}), "p", ["p", "f"]).chain(False) == ["p", "f"]
