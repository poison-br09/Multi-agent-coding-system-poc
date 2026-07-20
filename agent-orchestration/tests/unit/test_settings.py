from __future__ import annotations

from pathlib import Path

from agent_orchestration.config.settings import Settings


def test_defaults_load_without_env_file(tmp_workspace: dict[str, Path]) -> None:
    settings = Settings(
        REQUIREMENTS_DIR=tmp_workspace["requirements_dir"],
        DEVELOPMENT_WORK_DIR=tmp_workspace["development_work_dir"],
        _env_file=None,
    )
    assert settings.llm_provider == "fake"
    assert settings.max_manager_iterations == 20
    assert settings.max_task_retries == 2
    assert settings.max_handoffs_per_task == 3


def test_llm_provider_is_lowercased(tmp_workspace: dict[str, Path]) -> None:
    settings = Settings(
        LLM_PROVIDER="NEMOTRON",
        REQUIREMENTS_DIR=tmp_workspace["requirements_dir"],
        DEVELOPMENT_WORK_DIR=tmp_workspace["development_work_dir"],
        _env_file=None,
    )
    assert settings.llm_provider == "nemotron"


def test_paths_are_resolved_absolute(tmp_workspace: dict[str, Path]) -> None:
    settings = Settings(
        REQUIREMENTS_DIR=tmp_workspace["requirements_dir"],
        DEVELOPMENT_WORK_DIR=tmp_workspace["development_work_dir"],
        _env_file=None,
    )
    assert settings.requirements_dir.is_absolute()
    assert settings.development_work_dir.is_absolute()
