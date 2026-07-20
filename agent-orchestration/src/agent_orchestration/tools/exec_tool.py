"""Approved-command execution (handoff doc §12): argv-only subprocess calls
(never `shell=True`), confined to the workspace root, with per-command
timeout and output-size limits and full evidence capture.

A timeout is not raised as an exception -- it's returned as evidence with
`timed_out=True` and a conventional exit code of 124, so the calling agent
can report it as a failed step rather than the tool layer masking what
happened.
"""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from agent_orchestration.tools.command_policy import DEFAULT_ALLOWED_COMMANDS, validate_command
from agent_orchestration.tools.path_policy import resolve_workspace_path

_TIMEOUT_EXIT_CODE = 124


@dataclass(frozen=True)
class ExecutionEvidence:
    command: str
    working_directory: str
    exit_code: int
    duration_ms: int
    stdout: str
    stderr: str
    timed_out: bool
    stdout_truncated: bool
    stderr_truncated: bool


def _truncate(text: str, max_bytes: int) -> tuple[str, bool]:
    data = text.encode("utf-8")
    if len(data) <= max_bytes:
        return text, False
    return data[:max_bytes].decode("utf-8", errors="ignore"), True


def run_command(
    argv: list[str],
    *,
    workspace_root: Path,
    relative_cwd: str = ".",
    timeout_seconds: int = 120,
    max_output_bytes: int = 1_000_000,
    allowed_commands: frozenset[str] = DEFAULT_ALLOWED_COMMANDS,
) -> ExecutionEvidence:
    validate_command(argv, allowed_commands)
    cwd = resolve_workspace_path(workspace_root, relative_cwd)

    start = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(
            argv,
            cwd=cwd,
            capture_output=True,
            timeout=timeout_seconds,
            text=True,
        )
        exit_code = proc.returncode
        stdout, stderr = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        exit_code = _TIMEOUT_EXIT_CODE
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", errors="ignore")
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="ignore")

    duration_ms = int((time.monotonic() - start) * 1000)
    stdout, stdout_truncated = _truncate(stdout, max_output_bytes)
    stderr, stderr_truncated = _truncate(stderr, max_output_bytes)

    return ExecutionEvidence(
        command=" ".join(argv),
        working_directory=str(cwd),
        exit_code=exit_code,
        duration_ms=duration_ms,
        stdout=stdout,
        stderr=stderr,
        timed_out=timed_out,
        stdout_truncated=stdout_truncated,
        stderr_truncated=stderr_truncated,
    )
