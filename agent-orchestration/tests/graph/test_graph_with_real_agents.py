"""End-to-end integration of the real (Phase 9) capability agents inside the
full graph (Phase 8) -- exercises the tool_loop path (write_file, read_file,
finish) through execute_agent/review, not just the graph's routing logic
against scripted stand-ins.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_orchestration.agents.tool_loop import AgentStepEnvelope, FinishAction, ReadFileAction, WriteFileAction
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

from .helpers import run_graph, write_requirement_file


@pytest.mark.asyncio
async def test_real_agents_write_a_file_and_pass_review(tmp_workspace: dict[str, Path]) -> None:
    write_requirement_file(tmp_workspace, "AUTH-101", "Users must be able to log in.")

    work_item = WorkItem(
        work_item_id="wi_1",
        title="Implement login endpoint",
        description="Write app.py implementing a login endpoint.",
        capability="backend_engineering",
        requirement_file_ids=["AUTH-101"],
        acceptance_criteria=AcceptanceCriteria(description="Login works", criteria=["returns 200"]),
    )

    provider = FakeProvider(
        responses=[
            RequirementsAnalysis(objective="Ship a working login flow", domain_notes=["backend"]),
            Plan(work_items=[work_item]),
            AgentStepEnvelope(step=WriteFileAction(path="app.py", content="def login(): return 200")),
            AgentStepEnvelope(step=FinishAction(status="completed", summary="login endpoint implemented", confidence=0.9)),
            AgentStepEnvelope(step=ReadFileAction(path="app.py")),
            AgentStepEnvelope(step=FinishAction(status="completed", summary="looks good", confidence=0.9)),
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

    final_state = await run_graph(deps, run_id="run_real_agents")

    assert final_state["status"] == RunStatus.COMPLETED
    assert final_state["task_ledger"][0].status == TaskStatus.COMPLETED

    written_file = tmp_workspace["development_work_dir"] / "app.py"
    assert written_file.is_file()
    assert written_file.read_text() == "def login(): return 200"

    assert any(e.artifact.path == "app.py" for e in final_state["artifact_manifest"])
