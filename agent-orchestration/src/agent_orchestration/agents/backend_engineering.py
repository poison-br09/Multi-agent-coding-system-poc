from __future__ import annotations

from agent_orchestration.agents.base import ToolLoopAgent
from agent_orchestration.capabilities.definitions import BACKEND_ENGINEERING
from agent_orchestration.prompts import load_prompt


class BackendEngineeringAgent(ToolLoopAgent):
    """APIs, business logic, validation, integration, backend tests
    (handoff doc §21)."""

    capability = BACKEND_ENGINEERING
    capability_prompt = load_prompt("capabilities/backend_engineering")
