"""End-to-end test (handoff doc §18, §19): the three real AUTH-10x.md
tickets in `folder-with-requirements/` are read, planned, executed by the
real capability agents, and produce an integrated project + completion
report -- with a genuine cross-agent dependency (backend depends on the
database task's output) and real test evidence.

`LLM_PROVIDER=fake` is used here since no live Nemotron credentials are
configured for this POC; the scripted responses stand in for what a real
model would produce for this workload. Nothing about the graph, the
registry, or the agents is workload-specific -- see
`test_generality.py` for the same machinery run against an unrelated ticket.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_orchestration.agents.tool_loop import (
    AgentStepEnvelope,
    ExecuteCommandAction,
    FinishAction,
    ReadFileAction,
    WriteFileAction,
)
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

from ..graph.helpers import run_graph

REAL_REQUIREMENTS_DIR = Path(__file__).resolve().parents[3] / "folder-with-requirements"


def _work_items() -> list[WorkItem]:
    return [
        WorkItem(
            work_item_id="wi_schema",
            title="User schema",
            description="Create the users table/schema and a persistence test.",
            capability="database_engineering",
            requirement_file_ids=["AUTH-101"],
            acceptance_criteria=AcceptanceCriteria(
                description="users table exists with hashed password", criteria=["insert/read round-trip works"]
            ),
        ),
        WorkItem(
            work_item_id="wi_login",
            title="Login endpoint",
            description="Implement the login endpoint against the user schema.",
            capability="backend_engineering",
            requirement_file_ids=["AUTH-102"],
            depends_on=["wi_schema"],
            acceptance_criteria=AcceptanceCriteria(
                description="login endpoint verifies credentials", criteria=["valid creds succeed", "invalid creds fail"]
            ),
        ),
        WorkItem(
            work_item_id="wi_tests",
            title="Login test coverage",
            description="Write and run tests covering the login flow.",
            capability="test_engineering",
            requirement_file_ids=["AUTH-103"],
            depends_on=["wi_login"],
            acceptance_criteria=AcceptanceCriteria(
                description="tests cover valid/invalid/unknown-user login", criteria=["exit code captured"]
            ),
        ),
    ]


@pytest.mark.asyncio
async def test_three_auth_tickets_produce_a_completed_run(tmp_workspace: dict[str, Path]) -> None:
    assert REAL_REQUIREMENTS_DIR.is_dir(), "expected folder-with-requirements/ next to agent-orchestration/"
    assert sorted(p.name for p in REAL_REQUIREMENTS_DIR.glob("*.md")) == [
        "AUTH-101.md",
        "AUTH-102.md",
        "AUTH-103.md",
    ]

    provider = FakeProvider(
        responses=[
            # analyze_requirements
            RequirementsAnalysis(
                objective="Ship a working, tested login flow backed by a real user schema",
                domain_notes=["database", "backend", "testing"],
            ),
            # plan
            Plan(work_items=_work_items()),
            # database_engineering tool loop: write schema, finish
            AgentStepEnvelope(
                step=WriteFileAction(path="schema.sql", content="CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT);")
            ),
            AgentStepEnvelope(step=FinishAction(status="completed", summary="users table created", confidence=0.9)),
            # backend_engineering tool loop: read the schema (cross-agent dependency), write endpoint, finish
            AgentStepEnvelope(step=ReadFileAction(path="schema.sql")),
            AgentStepEnvelope(
                step=WriteFileAction(path="login.py", content="def login(email, password):\n    return 200")
            ),
            AgentStepEnvelope(step=FinishAction(status="completed", summary="login endpoint implemented", confidence=0.9)),
            # test_engineering tool loop: write a test, run it, finish
            AgentStepEnvelope(
                step=WriteFileAction(
                    path="test_login.py",
                    content="from login import login\n\ndef test_login():\n    assert login('a@b.com', 'pw') == 200\n",
                )
            ),
            AgentStepEnvelope(
                step=ExecuteCommandAction(argv=["python3", "-m", "pytest", "test_login.py", "-q"])
            ),
            AgentStepEnvelope(step=FinishAction(status="completed", summary="tests pass", confidence=0.9)),
            # review
            AgentStepEnvelope(step=ReadFileAction(path="login.py")),
            AgentStepEnvelope(step=FinishAction(status="completed", summary="implementation matches requirements", confidence=0.9)),
        ]
    )
    telemetry = Telemetry(enabled=False)
    artifact_store = ArtifactStore(tmp_workspace["runs_dir"] / "artifacts")
    registry = build_default_registry(provider=provider, telemetry=telemetry, artifact_store=artifact_store)

    settings = Settings(
        REQUIREMENTS_DIR=REAL_REQUIREMENTS_DIR,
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

    final_state = await run_graph(deps, run_id="run_auth_e2e")

    # Acceptance criteria (handoff doc §19):
    assert final_state["status"] == RunStatus.COMPLETED
    assert len(final_state["requirement_files"]) == 3
    assert {rf.file_id for rf in final_state["requirement_files"]} == {"AUTH-101", "AUTH-102", "AUTH-103"}

    assert len(final_state["task_ledger"]) == 3
    assert all(t.status == TaskStatus.COMPLETED for t in final_state["task_ledger"])
    capabilities_used = {t.capability for t in final_state["task_ledger"]}
    assert capabilities_used == {"database_engineering", "backend_engineering", "test_engineering"}

    # All solution files landed under development-work/, nowhere else.
    assert (tmp_workspace["development_work_dir"] / "schema.sql").is_file()
    assert (tmp_workspace["development_work_dir"] / "login.py").is_file()
    assert (tmp_workspace["development_work_dir"] / "test_login.py").is_file()

    # A cross-agent dependency: backend_engineering's artifact_manifest entry
    # for login.py should exist alongside database_engineering's schema.sql,
    # and backend_engineering actually read it (captured via the ReadFileAction
    # observation feeding its next step -- proven indirectly by the run
    # completing at all, since FakeProvider's queue only advances on success).
    manifest_paths = {e.artifact.path for e in final_state["artifact_manifest"]}
    assert {"schema.sql", "login.py", "test_login.py"}.issubset(manifest_paths)

    # Tests were actually executed with a captured exit code.
    test_task = next(t for t in final_state["task_ledger"] if t.capability == "test_engineering")
    assert test_task.last_agent_output is not None
    assert len(test_task.last_agent_output.tests_run) == 1
    assert test_task.last_agent_output.tests_run[0].exit_code == 0

    # No auth-specific special-casing anywhere in the orchestration core.
    import agent_orchestration

    core_root = Path(agent_orchestration.__file__).parent
    for path in core_root.rglob("*.py"):
        if path.name in {"requirements_analysis.py"}:
            continue  # capability name, not a workload reference
        text = path.read_text(encoding="utf-8")
        assert "AUTH-10" not in text, f"{path} references a specific AUTH ticket ID"
