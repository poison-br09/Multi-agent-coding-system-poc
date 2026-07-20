from __future__ import annotations

import pytest
from pydantic import BaseModel

from agent_orchestration.llm.fake import FakeProvider
from agent_orchestration.llm.provider import Message


class Plan(BaseModel):
    steps: list[str]


@pytest.mark.asyncio
async def test_fake_provider_replays_scripted_plain_text() -> None:
    provider = FakeProvider(responses=["first", "second"])
    r1 = await provider.generate(messages=[Message(role="user", content="hi")])
    r2 = await provider.generate(messages=[Message(role="user", content="hi")])
    assert r1.content == "first"
    assert r2.content == "second"
    assert len(provider.calls) == 2


@pytest.mark.asyncio
async def test_fake_provider_validates_structured_output() -> None:
    provider = FakeProvider(responses=[Plan(steps=["a", "b"])])
    result = await provider.generate(
        messages=[Message(role="user", content="plan this")], response_model=Plan
    )
    assert isinstance(result.parsed, Plan)
    assert result.parsed.steps == ["a", "b"]


@pytest.mark.asyncio
async def test_fake_provider_accepts_dict_for_structured_output() -> None:
    provider = FakeProvider(responses=[{"steps": ["x"]}])
    result = await provider.generate(
        messages=[Message(role="user", content="plan this")], response_model=Plan
    )
    assert result.parsed == Plan(steps=["x"])


@pytest.mark.asyncio
async def test_fake_provider_raises_scripted_exception() -> None:
    provider = FakeProvider(responses=[TimeoutError("boom")])
    with pytest.raises(TimeoutError):
        await provider.generate(messages=[Message(role="user", content="hi")])


@pytest.mark.asyncio
async def test_fake_provider_is_deterministic_across_runs() -> None:
    def factory(messages, response_model, metadata):
        return f"echo:{messages[-1].content}"

    provider = FakeProvider(default_factory=factory)
    r1 = await provider.generate(messages=[Message(role="user", content="ping")])
    r2 = await provider.generate(messages=[Message(role="user", content="ping")])
    assert r1.content == r2.content == "echo:ping"
