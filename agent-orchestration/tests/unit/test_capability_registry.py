from __future__ import annotations

from pathlib import Path

import pytest

from agent_orchestration.agents.tool_loop import AgentStepEnvelope, FinishAction
from agent_orchestration.artifacts.manifest_store import ArtifactStore
from agent_orchestration.capabilities.bootstrap import build_default_registry
from agent_orchestration.capabilities.definitions import ALL_CAPABILITIES, BACKEND_ENGINEERING
from agent_orchestration.capabilities.registry import CapabilityRegistry
from agent_orchestration.contracts.agent_io import AgentInput, RemainingBudgets
from agent_orchestration.contracts.enums import AgentRunStatus
from agent_orchestration.contracts.plan import AcceptanceCriteria
from agent_orchestration.errors import CapabilityNotFoundError
from agent_orchestration.llm.fake import FakeProvider
from agent_orchestration.observability.langfuse_client import Telemetry


def test_resolve_unknown_capability_raises() -> None:
    registry = CapabilityRegistry()
    with pytest.raises(CapabilityNotFoundError):
        registry.resolve("does_not_exist")


def test_register_and_resolve_returns_fresh_instance() -> None:
    registry = CapabilityRegistry()
    calls = []

    def factory():
        calls.append(1)
        return object()

    registry.register("thing", factory)
    registry.resolve("thing")
    registry.resolve("thing")
    assert len(calls) == 2  # a fresh instance per resolve -- no shared agent state across tasks


def _default_registry(tmp_path: Path, provider: FakeProvider) -> CapabilityRegistry:
    return build_default_registry(
        provider=provider,
        telemetry=Telemetry(enabled=False),
        artifact_store=ArtifactStore(tmp_path / "artifacts"),
    )


def test_default_registry_covers_all_declared_capabilities(tmp_path: Path) -> None:
    registry = _default_registry(tmp_path, FakeProvider())
    assert registry.available_capabilities() == sorted(ALL_CAPABILITIES)
    for capability in ALL_CAPABILITIES:
        assert registry.has_capability(capability)


def test_default_registry_gives_each_capability_a_fresh_agent(tmp_path: Path) -> None:
    registry = _default_registry(tmp_path, FakeProvider())
    first = registry.resolve(BACKEND_ENGINEERING)
    second = registry.resolve(BACKEND_ENGINEERING)
    assert first is not second
    assert first.capability == BACKEND_ENGINEERING


@pytest.mark.asyncio
async def test_real_agent_runs_tool_loop_and_reports_completed(tmp_path: Path) -> None:
    finish = AgentStepEnvelope(step=FinishAction(status="completed", summary="login endpoint implemented"))
    registry = _default_registry(tmp_path, FakeProvider(responses=[finish]))
    agent = registry.resolve(BACKEND_ENGINEERING)

    agent_input = AgentInput(
        run_id="run_1",
        task_id="task_1",
        capability=BACKEND_ENGINEERING,
        assignment="Implement login endpoint",
        acceptance_criteria=AcceptanceCriteria(description="works", criteria=["200 OK"]),
        relevant_requirement_text="Users must log in.",
        workspace_root=str(tmp_path),
        remaining_budgets=RemainingBudgets(handoffs=3, retries=2, manager_iterations=20),
    )
    output = await agent.run(agent_input)
    assert output.status == AgentRunStatus.COMPLETED
    assert output.summary == "login endpoint implemented"
