from __future__ import annotations

from pathlib import Path

import pytest

from agent_orchestration.errors import ToolExecutionError, WorkspaceSafetyViolation
from agent_orchestration.tools.fs_tools import ReadOnlyFsTools, WriteEnabledFsTools


def test_write_read_and_list(tmp_path: Path) -> None:
    tools = WriteEnabledFsTools(tmp_path)
    tools.write_file("src/app.py", "print('hi')")
    assert tools.read_file("src/app.py") == "print('hi')"
    assert tools.list_dir("src") == ["app.py"]


def test_patch_file_replaces_text(tmp_path: Path) -> None:
    tools = WriteEnabledFsTools(tmp_path)
    tools.write_file("app.py", "x = 1\n")
    tools.patch_file("app.py", "x = 1", "x = 2")
    assert tools.read_file("app.py") == "x = 2\n"


def test_patch_missing_target_raises(tmp_path: Path) -> None:
    tools = WriteEnabledFsTools(tmp_path)
    tools.write_file("app.py", "x = 1\n")
    with pytest.raises(ToolExecutionError):
        tools.patch_file("app.py", "y = 9", "y = 10")


def test_search_finds_matching_files(tmp_path: Path) -> None:
    tools = WriteEnabledFsTools(tmp_path)
    tools.write_file("src/a.py", "")
    tools.write_file("src/b.txt", "")
    matches = tools.search("*.py")
    assert matches == ["src/a.py"]


def test_read_only_tools_have_no_write_method(tmp_path: Path) -> None:
    tools = ReadOnlyFsTools(tmp_path)
    assert not hasattr(tools, "write_file")
    assert not hasattr(tools, "patch_file")


def test_read_only_tools_still_confined_to_workspace(tmp_path: Path) -> None:
    tools = ReadOnlyFsTools(tmp_path)
    with pytest.raises(WorkspaceSafetyViolation):
        tools.read_file("../outside.txt")
