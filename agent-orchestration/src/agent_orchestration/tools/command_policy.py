"""Command allowlisting (handoff doc §12): "Use command allowlists or command
families rather than arbitrary shell strings."

Commands are always executed as an argv list via `exec_tool.run_command`,
never `shell=True` -- that is what makes shell metacharacters in an argument
inert to the OS rather than something to reject here. The allowlist below is
the actual safety boundary: only approved executables (test runners, package
managers, git) may be invoked at all.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from pathlib import Path

import yaml

from agent_orchestration.errors import ToolPolicyViolation

logger = logging.getLogger(__name__)

_FALLBACK_ALLOWED_COMMANDS: frozenset[str] = frozenset(
    {"pytest", "python", "python3", "npm", "node", "npx", "git"}
)
_CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "command_allowlist.yaml"


def _load_allowed_commands() -> frozenset[str]:
    try:
        data = yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8"))
        commands = data["allowed_commands"]
        if not commands:
            raise ValueError("allowed_commands is empty")
        return frozenset(commands)
    except Exception:
        logger.warning(
            "could not load %s, falling back to the built-in command allowlist",
            _CONFIG_PATH,
            exc_info=True,
            extra={"event": "config_load_failed", "error_type": "configuration_error"},
        )
        return _FALLBACK_ALLOWED_COMMANDS


DEFAULT_ALLOWED_COMMANDS: frozenset[str] = _load_allowed_commands()


def validate_command(argv: list[str], allowed_commands: Iterable[str] = DEFAULT_ALLOWED_COMMANDS) -> None:
    if not argv:
        raise ToolPolicyViolation("empty command")

    executable = argv[0]
    if executable not in set(allowed_commands):
        raise ToolPolicyViolation(
            f"command not allowlisted: {executable!r}. Allowed: {sorted(allowed_commands)}"
        )
