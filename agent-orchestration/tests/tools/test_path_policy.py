from __future__ import annotations

from pathlib import Path

import pytest

from agent_orchestration.errors import WorkspaceSafetyViolation
from agent_orchestration.tools.path_policy import resolve_workspace_path


def test_resolves_simple_relative_path(tmp_path: Path) -> None:
    resolved = resolve_workspace_path(tmp_path, "src/app.py")
    assert resolved == (tmp_path.resolve() / "src" / "app.py")


def test_rejects_absolute_path(tmp_path: Path) -> None:
    with pytest.raises(WorkspaceSafetyViolation):
        resolve_workspace_path(tmp_path, "/etc/passwd")


def test_rejects_dot_dot_traversal_escape(tmp_path: Path) -> None:
    with pytest.raises(WorkspaceSafetyViolation):
        resolve_workspace_path(tmp_path, "../../etc/passwd")


def test_allows_dot_dot_that_stays_inside_root(tmp_path: Path) -> None:
    (tmp_path / "a" / "b").mkdir(parents=True)
    resolved = resolve_workspace_path(tmp_path, "a/b/../c.txt")
    assert resolved == (tmp_path.resolve() / "a" / "c.txt")


def test_rejects_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("top secret")
    (root / "escape_link").symlink_to(outside)

    with pytest.raises(WorkspaceSafetyViolation):
        resolve_workspace_path(root, "escape_link/secret.txt")
