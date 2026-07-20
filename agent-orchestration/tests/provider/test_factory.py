from __future__ import annotations

from pathlib import Path

import pytest

from agent_orchestration.config.settings import Settings
from agent_orchestration.errors import ConfigurationError
from agent_orchestration.llm.factory import build_provider
from agent_orchestration.llm.fake import FakeProvider
from agent_orchestration.llm.nemotron import NemotronProvider


def _settings(tmp_workspace: dict[str, Path], **overrides: object) -> Settings:
    return Settings(
        REQUIREMENTS_DIR=tmp_workspace["requirements_dir"],
        DEVELOPMENT_WORK_DIR=tmp_workspace["development_work_dir"],
        _env_file=None,
        **overrides,
    )


def test_fake_provider_selected_by_default(tmp_workspace: dict[str, Path]) -> None:
    provider = build_provider(_settings(tmp_workspace))
    assert isinstance(provider, FakeProvider)


def test_nemotron_provider_selected_with_credentials(tmp_workspace: dict[str, Path]) -> None:
    settings = _settings(
        tmp_workspace,
        LLM_PROVIDER="nemotron",
        LLM_BASE_URL="https://example.com/v1",
        LLM_API_KEY="secret",
        LLM_MODEL="nemotron-4",
    )
    provider = build_provider(settings)
    assert isinstance(provider, NemotronProvider)


def test_nemotron_provider_requires_credentials(tmp_workspace: dict[str, Path]) -> None:
    settings = _settings(tmp_workspace, LLM_PROVIDER="nemotron")
    with pytest.raises(ConfigurationError):
        build_provider(settings)


def test_unknown_provider_raises(tmp_workspace: dict[str, Path]) -> None:
    settings = _settings(tmp_workspace, LLM_PROVIDER="not-a-real-provider")
    with pytest.raises(ConfigurationError):
        build_provider(settings)
