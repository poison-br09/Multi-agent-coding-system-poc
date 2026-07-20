from __future__ import annotations

import httpx
import pytest
import respx
from pydantic import BaseModel

from agent_orchestration.llm.nemotron import NemotronProvider
from agent_orchestration.llm.provider import (
    LLMMalformedResponseError,
    LLMRateLimitError,
    LLMTimeoutError,
    Message,
)

BASE_URL = "https://fake-nemotron.example.com/v1"


class Plan(BaseModel):
    steps: list[str]


def _provider(max_retries: int = 2) -> NemotronProvider:
    return NemotronProvider(
        base_url=BASE_URL, api_key="test-key", model="nemotron-test", max_retries=max_retries
    )


def _chat_response(content: str, *, model: str = "nemotron-test") -> dict:
    return {
        "model": model,
        "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }


@pytest.mark.asyncio
@respx.mock
async def test_generate_returns_plain_text() -> None:
    respx.post(f"{BASE_URL}/chat/completions").mock(
        return_value=httpx.Response(200, json=_chat_response("hello there"))
    )
    provider = _provider()
    result = await provider.generate(messages=[Message(role="user", content="hi")])
    assert result.content == "hello there"
    assert result.usage.total_tokens == 15
    assert result.retries == 0
    await provider.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_generate_parses_structured_output() -> None:
    respx.post(f"{BASE_URL}/chat/completions").mock(
        return_value=httpx.Response(200, json=_chat_response('{"steps": ["a", "b"]}'))
    )
    provider = _provider()
    result = await provider.generate(
        messages=[Message(role="user", content="plan")], response_model=Plan
    )
    assert result.parsed == Plan(steps=["a", "b"])
    await provider.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_malformed_json_retries_then_raises() -> None:
    respx.post(f"{BASE_URL}/chat/completions").mock(
        return_value=httpx.Response(200, json=_chat_response("not json"))
    )
    provider = _provider(max_retries=1)
    with pytest.raises(LLMMalformedResponseError):
        await provider.generate(
            messages=[Message(role="user", content="plan")], response_model=Plan
        )
    await provider.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_timeout_raises_llm_timeout_error() -> None:
    respx.post(f"{BASE_URL}/chat/completions").mock(side_effect=httpx.ConnectTimeout("timed out"))
    provider = _provider(max_retries=1)
    with pytest.raises(LLMTimeoutError):
        await provider.generate(messages=[Message(role="user", content="hi")])
    await provider.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_rate_limit_raises_llm_rate_limit_error() -> None:
    respx.post(f"{BASE_URL}/chat/completions").mock(
        return_value=httpx.Response(429, text="slow down")
    )
    provider = _provider(max_retries=1)
    with pytest.raises(LLMRateLimitError):
        await provider.generate(messages=[Message(role="user", content="hi")])
    await provider.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_recovers_after_transient_failure() -> None:
    route = respx.post(f"{BASE_URL}/chat/completions")
    route.side_effect = [
        httpx.Response(429, text="slow down"),
        httpx.Response(200, json=_chat_response("recovered")),
    ]
    provider = _provider(max_retries=2)
    result = await provider.generate(messages=[Message(role="user", content="hi")])
    assert result.content == "recovered"
    assert result.retries == 1
    await provider.aclose()
