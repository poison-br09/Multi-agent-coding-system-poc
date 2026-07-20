"""NVIDIA Nemotron adapter (handoff doc §13) via an OpenAI-compatible
chat-completions endpoint. Structured output is requested through
`response_format: json_schema` and validated against `response_model`.

This is the only module that should ever import `httpx` for LLM calls --
everything else in the platform talks to `LLMProvider.generate(...)`.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from agent_orchestration.llm.provider import (
    LLMMalformedResponseError,
    LLMRateLimitError,
    LLMResult,
    LLMTimeoutError,
    LLMUsage,
    Message,
    ProviderCapabilities,
)


class NemotronProvider:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 60.0,
        max_retries: int = 2,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._model = model
        self._max_retries = max_retries
        self._client = client or httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            headers={"Authorization": f"Bearer {api_key}"},
        )

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            tool_calling=True,
            json_schema_output=True,
            streaming=True,
            reasoning_mode=True,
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
        payload: dict[str, Any] = {
            "model": model or self._model,
            "messages": [m.model_dump() for m in messages],
            "temperature": 0.2 if temperature is None else temperature,
        }
        if response_model is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": response_model.__name__,
                    "schema": response_model.model_json_schema(),
                    "strict": True,
                },
            }

        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._client.post("/chat/completions", json=payload)
            except httpx.TimeoutException as exc:
                last_error = LLMTimeoutError(f"Nemotron request timed out: {exc}")
                continue

            if response.status_code == 429:
                last_error = LLMRateLimitError(f"Nemotron rate limited: {response.text}")
                continue
            response.raise_for_status()

            data = response.json()
            choice = data["choices"][0]
            content = choice["message"]["content"]
            usage_data = data.get("usage", {})

            parsed: BaseModel | None = None
            if response_model is not None:
                try:
                    parsed = response_model.model_validate_json(content)
                except (ValidationError, json.JSONDecodeError) as exc:
                    last_error = LLMMalformedResponseError(
                        f"Nemotron structured output failed schema validation: {exc}"
                    )
                    continue

            return LLMResult(
                content=content,
                parsed=parsed,
                model=data.get("model", self._model),
                usage=LLMUsage(
                    prompt_tokens=usage_data.get("prompt_tokens", 0),
                    completion_tokens=usage_data.get("completion_tokens", 0),
                    total_tokens=usage_data.get("total_tokens", 0),
                ),
                retries=attempt,
                finish_reason=choice.get("finish_reason"),
            )

        assert last_error is not None
        raise last_error

    async def aclose(self) -> None:
        await self._client.aclose()
