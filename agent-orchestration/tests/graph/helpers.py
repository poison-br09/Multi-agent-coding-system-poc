from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any

from agent_orchestration.artifacts.manifest_store import ArtifactStore
from agent_orchestration.capabilities.registry import CapabilityRegistry
from agent_orchestration.config.settings import Settings
from agent_orchestration.contracts.agent_io import AgentOutput
from agent_orchestration.contracts.state import new_workflow_state
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.limits import GraphLimits
from agent_orchestration.graph.state_graph import compile_graph
from agent_orchestration.llm.fake import FakeProvider
from agent_orchestration.observability.langfuse_client import Telemetry


class ScriptedAgent:
    """Replays a queue of `AgentOutput`s across repeated `registry.resolve()`
    calls for the same capability -- the queue is shared via closure so a
    fresh agent *instance* per dispatch still sees consistent scripted
    behavior across retries/handoffs (mirrors `FakeProvider`'s design)."""

    def __init__(self, capability: str, outputs: deque[AgentOutput]) -> None:
        self.capability = capability
        self._outputs = outputs

    async def run(self, agent_input: Any) -> AgentOutput:
        if len(self._outputs) > 1:
            return self._outputs.popleft()
        return self._outputs[0]


def register_scripted(registry: CapabilityRegistry, capability: str, outputs: list[AgentOutput]) -> None:
    queue: deque[AgentOutput] = deque(outputs)
    registry.register(capability, lambda: ScriptedAgent(capability, queue))


def build_test_deps(
    tmp_workspace: dict[str, Path],
    *,
    registry: CapabilityRegistry,
    llm_responses: list[Any],
    max_manager_iterations: int = 20,
    max_task_retries: int = 2,
    max_handoffs_per_task: int = 3,
) -> GraphDeps:
    settings = Settings(
        REQUIREMENTS_DIR=tmp_workspace["requirements_dir"],
        DEVELOPMENT_WORK_DIR=tmp_workspace["development_work_dir"],
        _env_file=None,
    )
    return GraphDeps(
        settings=settings,
        provider=FakeProvider(responses=list(llm_responses)),
        registry=registry,
        artifact_store=ArtifactStore(tmp_workspace["runs_dir"] / "artifacts"),
        telemetry=Telemetry(enabled=False),
        limits=GraphLimits(
            max_manager_iterations=max_manager_iterations,
            max_task_retries=max_task_retries,
            max_handoffs_per_task=max_handoffs_per_task,
        ),
    )


def write_requirement_file(tmp_workspace: dict[str, Path], file_id: str, text: str) -> None:
    (tmp_workspace["requirements_dir"] / f"{file_id}.md").write_text(text, encoding="utf-8")


async def run_graph(deps: GraphDeps, *, run_id: str) -> dict:
    from langgraph.checkpoint.memory import InMemorySaver

    graph = compile_graph(deps, checkpointer=InMemorySaver())
    initial_state = new_workflow_state(run_id=run_id)
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": 50}
    return await graph.ainvoke(initial_state, config=config)
