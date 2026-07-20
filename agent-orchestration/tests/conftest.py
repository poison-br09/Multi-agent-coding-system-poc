from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from agent_orchestration.config.settings import Settings


@pytest.fixture
def tmp_workspace(tmp_path: Path) -> dict[str, Path]:
    """Isolated requirements/development-work/runs/logs dirs for a test run."""

    requirements_dir = tmp_path / "folder-with-requirements"
    development_work_dir = tmp_path / "development-work"
    runs_dir = tmp_path / "runs"
    logs_dir = tmp_path / "logs"
    for d in (requirements_dir, development_work_dir, runs_dir, logs_dir):
        d.mkdir(parents=True, exist_ok=True)
    yield {
        "requirements_dir": requirements_dir,
        "development_work_dir": development_work_dir,
        "runs_dir": runs_dir,
        "logs_dir": logs_dir,
    }
    shutil.rmtree(tmp_path, ignore_errors=True)


@pytest.fixture
def test_settings(tmp_workspace: dict[str, Path]) -> Settings:
    return Settings(
        LLM_PROVIDER="fake",
        LANGFUSE_ENABLED=False,
        REQUIREMENTS_DIR=tmp_workspace["requirements_dir"],
        DEVELOPMENT_WORK_DIR=tmp_workspace["development_work_dir"],
        RUNS_DIR=tmp_workspace["runs_dir"],
        LOGS_DIR=tmp_workspace["logs_dir"],
        _env_file=None,
    )
