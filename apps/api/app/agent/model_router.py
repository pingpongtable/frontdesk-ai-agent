"""Runs an agent on the configured primary model, falling back through an ordered list.

A model is skipped or abandoned when: the monthly token budget is spent (primary only),
the provider rate-limits or errors, or the call times out. Every successful call is
reported to ``on_usage`` so it can be written to usage_events.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage

from app.agent.llm import ModelFactory

log = logging.getLogger(__name__)


@dataclass
class ModelCall:
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


UsageSink = Callable[[ModelCall], Awaitable[None]]


class BudgetExhausted(Exception):
    pass


class AllModelsFailed(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("; ".join(f"{m}: {e}" for m, e in errors.items()))
        self.errors = errors


@dataclass
class RoutedResult[OutputT]:
    output: OutputT
    call: ModelCall
    attempts: list[str]


class ModelRouter:
    def __init__(
        self,
        factory: ModelFactory,
        primary: str,
        fallbacks: Sequence[str] = (),
        timeout_seconds: float = 30.0,
    ) -> None:
        self.factory = factory
        self.primary = primary
        self.fallbacks = [m for m in fallbacks if m != primary]
        self.timeout_seconds = timeout_seconds

    def chain(self, budget_exhausted: bool) -> list[str]:
        if budget_exhausted:
            if not self.fallbacks:
                raise BudgetExhausted("monthly token budget used and no fallback configured")
            return list(self.fallbacks)
        return [self.primary, *self.fallbacks]

    async def run[DepsT, OutputT](
        self,
        agent: Agent[DepsT, OutputT],
        prompt: str,
        *,
        deps: DepsT,
        history: list[ModelMessage] | None = None,
        budget_exhausted: bool = False,
        on_usage: UsageSink | None = None,
        **run_kwargs: Any,
    ) -> RoutedResult[OutputT]:
        errors: dict[str, str] = {}
        attempts: list[str] = []
        for name in self.chain(budget_exhausted):
            attempts.append(name)
            started = time.perf_counter()
            try:
                result = await asyncio.wait_for(
                    agent.run(
                        prompt,
                        model=self.factory(name),
                        deps=deps,
                        message_history=history,
                        **run_kwargs,
                    ),
                    timeout=self.timeout_seconds,
                )
            except TimeoutError:
                errors[name] = "timeout"
            except Exception as exc:  # rate limits, provider errors, bad output, ...
                errors[name] = f"{type(exc).__name__}: {exc}"[:300]
            else:
                usage = result.usage
                call = ModelCall(
                    model=name,
                    input_tokens=usage.input_tokens or 0,
                    output_tokens=usage.output_tokens or 0,
                    latency_ms=int((time.perf_counter() - started) * 1000),
                )
                if on_usage is not None:
                    await on_usage(call)
                return RoutedResult(output=result.output, call=call, attempts=attempts)
            log.warning("model %s failed, trying next: %s", name, errors[name])
        raise AllModelsFailed(errors)
