from __future__ import annotations

from agent_orchestration.agents.base import ToolLoopAgent
from agent_orchestration.capabilities.definitions import TEST_ENGINEERING
from agent_orchestration.prompts import load_prompt


class TestEngineeringAgent(ToolLoopAgent):
    """Test planning, test generation, execution, and evidence capture
    (handoff doc §21)."""

    capability = TEST_ENGINEERING
    capability_prompt = load_prompt("capabilities/test_engineering")
