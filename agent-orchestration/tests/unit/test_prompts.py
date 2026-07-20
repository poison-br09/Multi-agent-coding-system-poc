from __future__ import annotations

import pytest

from agent_orchestration.capabilities.definitions import ALL_CAPABILITIES
from agent_orchestration.prompts import load_prompt


def test_loads_a_top_level_prompt() -> None:
    text = load_prompt("analyze_requirements")
    assert text
    assert "ticket ID" in text


def test_loads_a_nested_capability_prompt() -> None:
    text = load_prompt("capabilities/backend_engineering")
    assert "backend" in text.lower()


def test_every_capability_has_a_prompt_file() -> None:
    for capability in ALL_CAPABILITIES:
        assert load_prompt(f"capabilities/{capability}")


def test_missing_prompt_raises() -> None:
    with pytest.raises(FileNotFoundError):
        load_prompt("does_not_exist")
