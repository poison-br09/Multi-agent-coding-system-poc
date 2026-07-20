from __future__ import annotations

from agent_orchestration.agents.base import ToolLoopAgent
from agent_orchestration.capabilities.definitions import FRONTEND_ENGINEERING
from agent_orchestration.prompts import load_prompt


class FrontendEngineeringAgent(ToolLoopAgent):
    """HTML/CSS/JavaScript UI and API integration (handoff doc §21)."""

    capability = FRONTEND_ENGINEERING
    capability_prompt = load_prompt("capabilities/frontend_engineering")
