"""The specialist contract (handoff doc §10).

Every agent -- stub or real -- implements only `run(AgentInput) -> AgentOutput`.
Agents receive tool instances and an `LLMProvider` through their constructor
(least-context: only what's needed to do the assignment), never global state.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from agent_orchestration.agents.tool_loop import run_tool_loop
from agent_orchestration.artifacts.manifest_store import ArtifactStore
from agent_orchestration.contracts.agent_io import AgentInput, AgentOutput
from agent_orchestration.llm.provider import LLMProvider
from agent_orchestration.observability.langfuse_client import Telemetry


@runtime_checkable
class BaseAgent(Protocol):
    capability: str

    async def run(self, agent_input: AgentInput) -> AgentOutput: ...


class ToolLoopAgent:
    """Base for every real capability agent (Phase 9): wires the shared
    LLM+tool loop (`agents.tool_loop.run_tool_loop`) with this capability's
    system prompt. Concrete subclasses set only `capability` and
    `capability_prompt` -- see `agents/backend_engineering.py` etc.
    """

    capability: str = "unset"
    capability_prompt: str = ""

    def __init__(self, *, provider: LLMProvider, telemetry: Telemetry, artifact_store: ArtifactStore) -> None:
        self._provider = provider
        self._telemetry = telemetry
        self._artifact_store = artifact_store

    async def run(self, agent_input: AgentInput) -> AgentOutput:
        return await run_tool_loop(
            agent_input,
            capability=self.capability,
            capability_prompt=self.capability_prompt,
            provider=self._provider,
            telemetry=self._telemetry,
            artifact_store=self._artifact_store,
        )
