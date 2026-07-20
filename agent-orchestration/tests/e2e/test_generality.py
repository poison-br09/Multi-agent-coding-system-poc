"""Generality check (handoff doc §18, §19): an unrelated requirement --
here, a documentation task with nothing to do with authentication -- routes
through the exact same graph, registry, and agents as the AUTH workload,
with zero workload-specific code anywhere in the orchestration core.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_orchestration.agents.tool_loop import AgentStepEnvelope, FinishAction, WriteFileAction
from agent_orchestration.artifacts.manifest_store import ArtifactStore
from agent_orchestration.capabilities.bootstrap import build_default_registry
from agent_orchestration.config.settings import Settings
from agent_orchestration.contracts.acceptance import AcceptanceCriteria
from agent_orchestration.contracts.enums import RunStatus, TaskStatus
from agent_orchestration.contracts.plan import Plan, WorkItem
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.limits import GraphLimits
from agent_orchestration.graph.nodes.analyze_requirements import RequirementsAnalysis
from agent_orchestration.llm.fake import FakeProvider
from agent_orchestration.observability.langfuse_client import Telemetry

from ..graph.helpers import run_graph, write_requirement_file


@pytest.mark.asyncio
async def test_unrelated_documentation_ticket_routes_without_auth_specific_code(
    tmp_workspace: dict[str, Path],
) -> None:
    write_requirement_file(
        tmp_workspace,
        "DOCS-1",
        "Write a short CONTRIBUTING.md explaining how to run the test suite locally.",
    )

    work_item = WorkItem(
        work_item_id="wi_docs",
        title="Contributing guide",
        description="Write CONTRIBUTING.md explaining how to run the test suite locally.",
        capability="documentation",
        requirement_file_ids=["DOCS-1"],
        acceptance_criteria=AcceptanceCriteria(
            description="CONTRIBUTING.md exists and explains the test command", criteria=["mentions pytest"]
        ),
    )

    provider = FakeProvider(
        responses=[
            RequirementsAnalysis(objective="Document the local test workflow", domain_notes=["documentation"]),
            Plan(work_items=[work_item]),
            AgentStepEnvelope(
                step=WriteFileAction(path="CONTRIBUTING.md", content="Run tests with: pytest -q\n")
            ),
            AgentStepEnvelope(step=FinishAction(status="completed", summary="wrote CONTRIBUTING.md", confidence=0.9)),
            AgentStepEnvelope(step=FinishAction(status="completed", summary="reads fine", confidence=0.9)),
        ]
    )
    telemetry = Telemetry(enabled=False)
    artifact_store = ArtifactStore(tmp_workspace["runs_dir"] / "artifacts")
    registry = build_default_registry(provider=provider, telemetry=telemetry, artifact_store=artifact_store)

    settings = Settings(
        REQUIREMENTS_DIR=tmp_workspace["requirements_dir"],
        DEVELOPMENT_WORK_DIR=tmp_workspace["development_work_dir"],
        _env_file=None,
    )
    deps = GraphDeps(
        settings=settings,
        provider=provider,
        registry=registry,
        artifact_store=artifact_store,
        telemetry=telemetry,
        limits=GraphLimits(max_manager_iterations=20, max_task_retries=2, max_handoffs_per_task=3),
    )

    final_state = await run_graph(deps, run_id="run_generality")

    assert final_state["status"] == RunStatus.COMPLETED
    assert final_state["task_ledger"][0].status == TaskStatus.COMPLETED
    assert final_state["task_ledger"][0].capability == "documentation"
    assert (tmp_workspace["development_work_dir"] / "CONTRIBUTING.md").is_file()

    # No orchestration-core module references this workload, the AUTH
    # workload, or any other ticket-specific string.
    import agent_orchestration

    core_root = Path(agent_orchestration.__file__).parent
    for path in core_root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "DOCS-1" not in text
        assert "CONTRIBUTING" not in text
        assert "AUTH-10" not in text
