"""Filesystem tools (handoff doc §12): read/write/patch/list/search, with
read-only and write-enabled tool sets kept as separate classes so a
capability like `code_review` can be handed only `ReadOnlyFsTools`.

All paths are relative to `workspace_root` and resolved through
`path_policy.resolve_workspace_path` before every access.
"""

from __future__ import annotations

from pathlib import Path

from agent_orchestration.errors import ToolExecutionError
from agent_orchestration.tools.path_policy import resolve_workspace_path


class ReadOnlyFsTools:
    def __init__(self, workspace_root: Path) -> None:
        self._root = workspace_root.resolve()

    @property
    def workspace_root(self) -> Path:
        return self._root

    def read_file(self, relative_path: str) -> str:
        path = resolve_workspace_path(self._root, relative_path)
        if not path.is_file():
            raise ToolExecutionError(f"not a file: {relative_path}")
        return path.read_text(encoding="utf-8")

    def list_dir(self, relative_path: str = ".") -> list[str]:
        path = resolve_workspace_path(self._root, relative_path)
        if not path.is_dir():
            raise ToolExecutionError(f"not a directory: {relative_path}")
        return sorted(p.name for p in path.iterdir())

    def search(self, pattern: str, relative_path: str = ".") -> list[str]:
        path = resolve_workspace_path(self._root, relative_path)
        return sorted(str(p.relative_to(self._root)) for p in path.rglob(pattern) if p.is_file())


class WriteEnabledFsTools(ReadOnlyFsTools):
    """Superset of `ReadOnlyFsTools` with write/patch. Only handed to
    capabilities whose assignment requires modifying `development-work/`."""

    def write_file(self, relative_path: str, content: str) -> Path:
        path = resolve_workspace_path(self._root, relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def patch_file(self, relative_path: str, old_text: str, new_text: str) -> Path:
        path = resolve_workspace_path(self._root, relative_path)
        if not path.is_file():
            raise ToolExecutionError(f"cannot patch, not a file: {relative_path}")
        current = path.read_text(encoding="utf-8")
        if old_text not in current:
            raise ToolExecutionError(f"patch target text not found in {relative_path}")
        path.write_text(current.replace(old_text, new_text, 1), encoding="utf-8")
        return path
