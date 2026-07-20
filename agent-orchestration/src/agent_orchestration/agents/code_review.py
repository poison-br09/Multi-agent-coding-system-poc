from __future__ import annotations

from agent_orchestration.agents.base import ToolLoopAgent
from agent_orchestration.capabilities.definitions import CODE_REVIEW
from agent_orchestration.prompts import load_prompt


class CodeReviewAgent(ToolLoopAgent):
    """Requirement, quality, security, and integration findings
    (handoff doc §21)."""

    capability = CODE_REVIEW
    capability_prompt = load_prompt("capabilities/code_review")
