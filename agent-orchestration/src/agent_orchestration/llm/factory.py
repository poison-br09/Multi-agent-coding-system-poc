"""Provider factory selected through environment configuration (handoff doc §13).

Swapping models/hosts is a `Settings.llm_provider` change, never a graph or
agent rewrite.
"""

from __future__ import annotations

from agent_orchestration.config.settings import Settings
from agent_orchestration.errors import ConfigurationError
from agent_orchestration.llm.fake import FakeProvider
from agent_orchestration.llm.nemotron import NemotronProvider
from agent_orchestration.llm.provider import LLMProvider


def build_provider(settings: Settings) -> LLMProvider:
    provider = settings.llm_provider

    if provider == "fake":
        return FakeProvider(model=settings.llm_model)

    if provider == "nemotron":
        if not settings.llm_base_url or not settings.llm_api_key:
            raise ConfigurationError(
                "LLM_BASE_URL and LLM_API_KEY are required when LLM_PROVIDER=nemotron"
            )
        return NemotronProvider(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout=settings.llm_timeout_seconds,
        )

    raise ConfigurationError(f"Unknown LLM_PROVIDER: {provider!r}")
