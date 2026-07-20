"""Runs the AUTH-101/102/103 workload with a scripted `FakeProvider` (the
same scenario as `tests/e2e/test_auth_workload.py`) and writes sample run
output -- task ledger, completion report, artifact manifest -- to
`../poc-evidence/` (handoff doc §20 deliverables).

Not part of the installed package: a one-off developer script, run as
`python scripts/generate_poc_evidence.py` from `agent-orchestration/`.

This stands in for a live Nemotron run since no real credentials are
configured for this POC (see README "Known limitations"). Re-running this
script against `LLM_PROVIDER=nemotron` requires replacing the scripted
`FakeProvider` below with `llm.factory.build_provider(settings)`.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agent_orchestration.agents.tool_loop import (  # noqa: E402
    AgentStepEnvelope,
    ExecuteCommandAction,
    FinishAction,
    ReadFileAction,
    WriteFileAction,
)
from agent_orchestration.artifacts.manifest_store import ArtifactStore  # noqa: E402
from agent_orchestration.capabilities.bootstrap import build_default_registry  # noqa: E402
from agent_orchestration.config.settings import Settings  # noqa: E402
from agent_orchestration.contracts.acceptance import AcceptanceCriteria  # noqa: E402
from agent_orchestration.contracts.plan import Plan, WorkItem  # noqa: E402
from agent_orchestration.contracts.state import new_workflow_state  # noqa: E402
from agent_orchestration.graph.deps import GraphDeps  # noqa: E402
from agent_orchestration.graph.limits import GraphLimits  # noqa: E402
from agent_orchestration.graph.nodes.analyze_requirements import RequirementsAnalysis  # noqa: E402
from agent_orchestration.graph.state_graph import compile_graph  # noqa: E402
from agent_orchestration.llm.fake import FakeProvider  # noqa: E402
from agent_orchestration.observability.langfuse_client import Telemetry  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402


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
                description="login endpoint verifies credentials",
                criteria=["valid creds succeed", "invalid creds fail"],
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


async def main() -> None:
    evidence_dir = REPO_ROOT / "poc-evidence"
    evidence_dir.mkdir(exist_ok=True)
    dev_work_dir = evidence_dir / "development-work-sample"
    if dev_work_dir.exists():
        shutil.rmtree(dev_work_dir)
    dev_work_dir.mkdir()
    runs_dir = evidence_dir / "runs-sample"
    if runs_dir.exists():
        shutil.rmtree(runs_dir)
    runs_dir.mkdir()

    provider = FakeProvider(
        responses=[
            RequirementsAnalysis(
                objective="Ship a working, tested login flow backed by a real user schema",
                domain_notes=["database", "backend", "testing"],
            ),
            Plan(work_items=_work_items()),
            AgentStepEnvelope(
                step=WriteFileAction(
                    path="schema.sql",
                    content="CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT);",
                )
            ),
            AgentStepEnvelope(step=FinishAction(status="completed", summary="users table created", confidence=0.9)),
            AgentStepEnvelope(step=ReadFileAction(path="schema.sql")),
            AgentStepEnvelope(
                step=WriteFileAction(path="login.py", content="def login(email, password):\n    return 200")
            ),
            AgentStepEnvelope(
                step=FinishAction(status="completed", summary="login endpoint implemented", confidence=0.9)
            ),
            AgentStepEnvelope(
                step=WriteFileAction(
                    path="test_login.py",
                    content="from login import login\n\ndef test_login():\n    assert login('a@b.com', 'pw') == 200\n",
                )
            ),
            AgentStepEnvelope(step=ExecuteCommandAction(argv=["python3", "-m", "pytest", "test_login.py", "-q"])),
            AgentStepEnvelope(step=FinishAction(status="completed", summary="tests pass", confidence=0.9)),
            AgentStepEnvelope(step=ReadFileAction(path="login.py")),
            AgentStepEnvelope(
                step=FinishAction(status="completed", summary="implementation matches requirements", confidence=0.9)
            ),
        ]
    )
    telemetry = Telemetry(enabled=False)
    artifact_store = ArtifactStore(runs_dir / "artifacts")
    registry = build_default_registry(provider=provider, telemetry=telemetry, artifact_store=artifact_store)

    settings = Settings(
        REQUIREMENTS_DIR=REPO_ROOT / "folder-with-requirements",
        DEVELOPMENT_WORK_DIR=dev_work_dir,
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

    graph = compile_graph(deps, checkpointer=InMemorySaver())
    run_id = "poc-evidence-sample-run"
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": 50}
    final_state = await graph.ainvoke(new_workflow_state(run_id=run_id), config=config)

    task_ledger = [
        {
            "task_id": t.task_id,
            "work_item_id": t.work_item_id,
            "capability": t.capability,
            "status": t.status.value,
            "retry_count": t.retry_count,
            "handoff_count": t.handoff_count,
            "result_summary": t.result_summary,
        }
        for t in final_state["task_ledger"]
    ]
    (evidence_dir / "sample_task_ledger.json").write_text(json.dumps(task_ledger, indent=2))

    completion_report = json.loads((artifact_store.root / "completion_report").glob("*.txt").__next__().read_text())
    (evidence_dir / "sample_completion_report.json").write_text(json.dumps(completion_report, indent=2))

    manifest = [
        {"artifact_id": e.artifact.artifact_id, "kind": e.artifact.kind, "path": e.artifact.path}
        for e in final_state["artifact_manifest"]
    ]
    (evidence_dir / "sample_artifact_manifest.json").write_text(json.dumps(manifest, indent=2))

    print(f"run status: {final_state['status']}")
    print(f"evidence written to: {evidence_dir}")


if __name__ == "__main__":
    asyncio.run(main())
