from __future__ import annotations

from pathlib import Path

import pytest

from agent_orchestration.errors import ToolPolicyViolation
from agent_orchestration.tools import command_policy
from agent_orchestration.tools.command_policy import DEFAULT_ALLOWED_COMMANDS, validate_command


def test_allowlisted_command_passes() -> None:
    validate_command(["pytest", "-q", "tests/"])


def test_empty_command_rejected() -> None:
    with pytest.raises(ToolPolicyViolation):
        validate_command([])


def test_non_allowlisted_executable_rejected() -> None:
    with pytest.raises(ToolPolicyViolation):
        validate_command(["rm", "-rf", "/"])


def test_metacharacters_in_an_argument_are_inert_under_argv_execution() -> None:
    # No shell is ever involved (see exec_tool.run_command), so this is just an
    # (unusual) literal argument to an allowlisted executable -- not rejected.
    validate_command(["pytest", "tests/ && rm -rf /"])


def test_custom_allowlist_is_respected() -> None:
    validate_command(["make", "build"], allowed_commands={"make"})
    with pytest.raises(ToolPolicyViolation):
        validate_command(["pytest"], allowed_commands={"make"})


def test_default_allowlist_is_loaded_from_config_file() -> None:
    assert DEFAULT_ALLOWED_COMMANDS == {"pytest", "python", "python3", "npm", "node", "npx", "git"}


def test_missing_config_file_falls_back_to_builtin_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(command_policy, "_CONFIG_PATH", tmp_path / "does_not_exist.yaml")
    assert command_policy._load_allowed_commands() == command_policy._FALLBACK_ALLOWED_COMMANDS


def test_empty_config_file_falls_back_to_builtin_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bad_config = tmp_path / "command_allowlist.yaml"
    bad_config.write_text("allowed_commands: []\n")
    monkeypatch.setattr(command_policy, "_CONFIG_PATH", bad_config)
    assert command_policy._load_allowed_commands() == command_policy._FALLBACK_ALLOWED_COMMANDS
