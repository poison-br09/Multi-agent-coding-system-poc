from __future__ import annotations

from pathlib import Path

from agent_orchestration.tools.exec_tool import run_command


def test_successful_command_captures_evidence(tmp_path: Path) -> None:
    evidence = run_command(["python3", "-c", "print('hello')"], workspace_root=tmp_path)
    assert evidence.exit_code == 0
    assert "hello" in evidence.stdout
    assert not evidence.timed_out
    assert evidence.duration_ms >= 0


def test_non_zero_exit_code_is_captured_not_raised(tmp_path: Path) -> None:
    evidence = run_command(
        ["python3", "-c", "import sys; sys.exit(3)"], workspace_root=tmp_path
    )
    assert evidence.exit_code == 3
    assert not evidence.timed_out


def test_timeout_is_captured_as_evidence_not_an_exception(tmp_path: Path) -> None:
    evidence = run_command(
        ["python3", "-c", "import time; time.sleep(5)"],
        workspace_root=tmp_path,
        timeout_seconds=1,
    )
    assert evidence.timed_out is True
    assert evidence.exit_code == 124


def test_output_is_truncated_beyond_limit(tmp_path: Path) -> None:
    evidence = run_command(
        ["python3", "-c", "print('x' * 1000)"],
        workspace_root=tmp_path,
        max_output_bytes=10,
    )
    assert evidence.stdout_truncated is True
    assert len(evidence.stdout.encode("utf-8")) <= 10


def test_cwd_is_confined_to_workspace(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    evidence = run_command(["python3", "-c", "print('ok')"], workspace_root=tmp_path, relative_cwd="sub")
    assert evidence.working_directory == str((tmp_path / "sub").resolve())
