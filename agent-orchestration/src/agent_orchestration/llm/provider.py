"""Provider-neutral LLM interface (handoff doc §13).

Nothing outside this module and its adapters (`fake.py`, `nemotron.py`) may
import a provider SDK type. Agents, graph nodes, and prompts talk only to
`LLMProvider.generate(...)` and `LLMResult` -- swapping Nemotron for another
OpenAI-compatible host is a `factory.py` + config change, never a rewrite of
agent logic.
"""

from __future__ import annotations

from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel

from agent_orchestration.errors import ProviderError


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ProviderCapabilities(BaseModel):
    tool_calling: bool = False
    json_schema_output: bool = False
    streaming: bool = False
    reasoning_mode: bool = False
    token_accounting: bool = False


class LLMUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class LLMResult(BaseModel):
    content: str
    parsed: BaseModel | None = None
    model: str
    usage: LLMUsage = LLMUsage()
    retries: int = 0
    finish_reason: str | None = None

    model_config = {"arbitrary_types_allowed": True}


class LLMTimeoutError(ProviderError):
    pass


class LLMRateLimitError(ProviderError):
    pass


class LLMMalformedResponseError(ProviderError):
    pass


@runtime_checkable
class LLMProvider(Protocol):
    """Structural protocol -- any object with this shape is a valid provider."""

    @property
    def capabilities(self) -> ProviderCapabilities: ...

    async def generate(
        self,
        *,
        messages: list[Message],
        response_model: type[BaseModel] | None = None,
        model: str | None = None,
        temperature: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> LLMResult: ...
