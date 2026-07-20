from __future__ import annotations

from agent_orchestration.agents.base import ToolLoopAgent
from agent_orchestration.capabilities.definitions import DATABASE_ENGINEERING
from agent_orchestration.prompts import load_prompt


class DatabaseEngineeringAgent(ToolLoopAgent):
    """Schema, migrations, connection configuration, persistence tests
    (handoff doc §21)."""

    capability = DATABASE_ENGINEERING
    capability_prompt = load_prompt("capabilities/database_engineering")
