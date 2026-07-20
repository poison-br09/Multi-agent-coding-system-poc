"""Deterministic fake provider used by graph/agent tests (handoff doc §13).

No network calls, no randomness. Tests script exact responses so graph
routing (retry/handoff/replan/blocked/etc.) can be exercised deterministically
without live model access.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from agent_orchestration.llm.provider import (
    LLMResult,
    LLMUsage,
    Message,
    ProviderCapabilities,
)

ScriptedResponse = str | BaseModel | dict[str, Any] | Exception
ResponseFactory = Callable[[list[Message], type[BaseModel] | None, dict[str, Any] | None], ScriptedResponse]


class FakeProvider:
    """Replays a queue of scripted responses, or falls back to a factory.

    Usage:
        provider = FakeProvider(responses=[MyPlan(...), "plain text reply"])
        result = await provider.generate(messages=[...], response_model=MyPlan)
    """

    def __init__(
        self,
        responses: list[ScriptedResponse] | None = None,
        default_factory: ResponseFactory | None = None,
        model: str = "fake-model",
    ) -> None:
        self._responses: list[ScriptedResponse] = list(responses or [])
        self._default_factory = default_factory
        self._model = model
        self.calls: list[dict[str, Any]] = []

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            tool_calling=False,
            json_schema_output=True,
            streaming=False,
            reasoning_mode=False,
            token_accounting=True,
        )

    async def generate(
        self,
        *,
        messages: list[Message],
        response_model: type[BaseModel] | None = None,
        model: str | None = None,
        temperature: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> LLMResult:
        self.calls.append(
            {
                "messages": messages,
                "response_model": response_model,
                "model": model,
                "temperature": temperature,
                "metadata": metadata,
            }
        )

        if self._responses:
            item = self._responses.pop(0)
        elif self._default_factory is not None:
            item = self._default_factory(messages, response_model, metadata)
        else:
            item = ""

        if isinstance(item, Exception):
            raise item

        parsed: BaseModel | None = None
        if response_model is not None:
            parsed = item if isinstance(item, response_model) else response_model.model_validate(item)
            content = parsed.model_dump_json()
        else:
            content = item if isinstance(item, str) else str(item)

        prompt_tokens = sum(len(m.content.split()) for m in messages)
        completion_tokens = len(content.split())
        return LLMResult(
            content=content,
            parsed=parsed,
            model=model or self._model,
            usage=LLMUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            ),
            retries=0,
            finish_reason="stop",
        )
