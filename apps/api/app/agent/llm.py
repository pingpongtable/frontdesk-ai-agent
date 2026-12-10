"""Builds chat models: OpenRouter models in live mode, a deterministic local stand-in offline."""

import re
from collections.abc import Callable
from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openrouter import OpenRouterProvider

from app.config import Settings

ModelFactory = Callable[[str], Model]

# Tools the offline model calls once per turn to "look things up" before answering.
_OFFLINE_LOOKUP_TOOLS = ("search_packages",)


def openrouter_factory(settings: Settings) -> ModelFactory:
    provider: OpenRouterProvider | None = None

    def build(name: str) -> Model:
        nonlocal provider
        if provider is None:
            if settings.openrouter_api_key is None:
                raise RuntimeError("OPENROUTER_API_KEY is not set (or use MODEL_MODE=offline)")
            provider = OpenRouterProvider(
                api_key=settings.openrouter_api_key.get_secret_value(),
                app_title=settings.app_name,
            )
        return OpenAIChatModel(name, provider=provider)

    return build


def _last_user_text(messages: list[ModelMessage]) -> str:
    for message in reversed(messages):
        if isinstance(message, ModelRequest):
            for part in message.parts:
                if isinstance(part, UserPromptPart) and isinstance(part.content, str):
                    return part.content
    return ""


def _tool_results_since_user(messages: list[ModelMessage]) -> list[Any]:
    results: list[Any] = []
    for message in reversed(messages):
        if isinstance(message, ModelRequest):
            if any(isinstance(p, UserPromptPart) for p in message.parts):
                break
            results.extend(p.content for p in message.parts if isinstance(p, ToolReturnPart))
    return results


_PASSAGE = re.compile(r"\[(S\d+)\] ([^\n]*)\n(.*?)(?=\n\n\[S\d+\]|\Z)", re.S)


def offline_reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    """Deterministic stand-in for a chat model: answer from passages in the prompt, or look
    up once with a search tool, then answer from what it found."""
    user_text = _last_user_text(messages)
    passages = _PASSAGE.findall(user_text)
    results = _tool_results_since_user(messages)
    lookup = [t for t in info.function_tools if t.name in _OFFLINE_LOOKUP_TOOLS]
    if lookup and not results:
        # Skills with a lookup tool (booking) use it first, even when passages are given,
        # so the customer gets the package picker.
        question = _PASSAGE.split(user_text)[0].split("\n\nPassages")[0].strip()
        return ModelResponse(parts=[ToolCallPart(lookup[0].name, {"query": question})])
    if passages and not lookup:
        label, _title, content = passages[0]
        content = re.sub(r"^#+\s.*\n+", "", content).strip()
        return _respond(
            info,
            {
                "text": f"Here's what I found: {content[:400]}",
                "source_ids": [p[0] for p in passages[:2]],
                "sure": True,
            },
        )

    found: list[dict[str, Any]] = []
    for r in results:
        if isinstance(r, list):
            found.extend(x for x in r if isinstance(x, dict))
    if found:
        first = found[0]
        snippet = str(first.get("content") or first.get("description") or first.get("name"))
        snippet = re.sub(r"^#+\s.*\n+", "", snippet).strip()  # drop a leading markdown heading
        text = f"Here's what I found: {snippet[:400]}"
        ids = [str(x["id"]) for x in found[:2] if "id" in x and "content" in x]
        output = {"text": text, "source_ids": ids, "sure": True}
    elif lookup:
        output = {
            "text": "I'm not sure about that. I can connect you with our team.",
            "source_ids": [],
            "sure": False,
        }
    else:
        output = {"text": "Happy to help! What would you like to know?", "source_ids": []}

    return _respond(info, output)


def _respond(info: AgentInfo, output: dict[str, Any]) -> ModelResponse:
    """Reply the way the agent expects: an output tool call, or plain text with the
    ``SOURCES:`` line the skills use."""
    if info.output_tools:
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, output)])
    ids = output.get("source_ids") or []
    sources = ", ".join(ids) if ids else "none"
    return ModelResponse(parts=[TextPart(f"{output['text']}\nSOURCES: {sources}")])


def offline_factory(_: Settings | None = None) -> ModelFactory:
    return lambda name: FunctionModel(offline_reply, model_name=f"offline/{name}")


def model_factory(settings: Settings) -> ModelFactory:
    return (
        offline_factory(settings)
        if settings.model_mode == "offline"
        else openrouter_factory(settings)
    )
