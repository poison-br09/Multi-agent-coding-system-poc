from __future__ import annotations

from agent_orchestration.agents.base import ToolLoopAgent
from agent_orchestration.capabilities.definitions import DOCUMENTATION
from agent_orchestration.prompts import load_prompt


class DocumentationAgent(ToolLoopAgent):
    """README, setup instructions, architecture and completion notes
    (handoff doc §21)."""

    capability = DOCUMENTATION
    capability_prompt = load_prompt("capabilities/documentation")
