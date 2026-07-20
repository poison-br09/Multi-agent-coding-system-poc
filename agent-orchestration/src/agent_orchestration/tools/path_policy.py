"""Path resolution and validation (handoff doc §12).

Every filesystem tool resolves paths through `resolve_workspace_path` before
touching disk. Absolute-path escapes, `..` traversal, and symlinks that point
outside the workspace root are all rejected the same way -- by resolving to a
real, absolute path and checking containment, not by pattern-matching the
input string.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from agent_orchestration.errors import WorkspaceSafetyViolation


def resolve_workspace_path(workspace_root: Path, relative_path: str) -> Path:
    """Resolve `relative_path` against `workspace_root`, guaranteeing the
    result stays inside it. Raises `WorkspaceSafetyViolation` otherwise.

    `workspace_root` itself is trusted to already be an approved directory
    (e.g. `development-work/`); this function only guards against a single
    tool call escaping it.
    """

    if PurePosixPath(relative_path).is_absolute() or Path(relative_path).is_absolute():
        raise WorkspaceSafetyViolation(
            f"absolute paths are not allowed, got: {relative_path!r}"
        )

    root = workspace_root.resolve()
    candidate = (root / relative_path).resolve()

    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise WorkspaceSafetyViolation(
            f"path escapes workspace root {root}: {relative_path!r} -> {candidate}"
        ) from exc

    return candidate
