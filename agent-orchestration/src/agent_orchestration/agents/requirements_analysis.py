from __future__ import annotations

from agent_orchestration.agents.base import ToolLoopAgent
from agent_orchestration.capabilities.definitions import REQUIREMENTS_ANALYSIS
from agent_orchestration.prompts import load_prompt


class RequirementsAnalysisAgent(ToolLoopAgent):
    """Classifies tickets, infers shared objective, identifies dependencies
    and ambiguity (handoff doc §21)."""

    capability = REQUIREMENTS_ANALYSIS
    capability_prompt = load_prompt("capabilities/requirements_analysis")
