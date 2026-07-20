from __future__ import annotations

import operator
from typing import get_type_hints

import pytest
from pydantic import ValidationError

from agent_orchestration.contracts.agent_io import (
    AgentInput,
    AgentOutput,
    HandoffRequest,
    RemainingBudgets,
)
from agent_orchestration.contracts.artifacts import ArtifactManifestEntry, ArtifactRef
from agent_orchestration.contracts.enums import AgentRunStatus, RunStatus, TaskStatus
from agent_orchestration.contracts.plan import AcceptanceCriteria, TaskRecord, WorkItem
from agent_orchestration.contracts.state import UsageTotals, WorkflowState, new_workflow_state


def _artifact_ref(artifact_id: str = "artifact_1") -> ArtifactRef:
    return ArtifactRef(
        artifact_id=artifact_id,
        kind="source_file",
        path="src/app.py",
        created_at="2026-01-01T00:00:00Z",
    )


def test_artifact_ref_round_trip() -> None:
    ref = _artifact_ref()
    restored = ArtifactRef.model_validate_json(ref.model_dump_json())
    assert restored == ref


def test_artifact_ref_is_frozen() -> None:
    ref = _artifact_ref()
    with pytest.raises(ValidationError):
        ref.artifact_id = "other"  # type: ignore[misc]


def test_work_item_requires_capability_and_criteria() -> None:
    item = WorkItem(
        work_item_id="wi_1",
        title="Add login endpoint",
        description="Implement POST /login",
        capability="backend_engineering",
        acceptance_criteria=AcceptanceCriteria(description="Login works", criteria=["returns 200"]),
    )
    assert item.depends_on == []
    with pytest.raises(ValidationError):
        WorkItem(work_item_id="wi_2", title="x", description="y")  # missing capability/criteria


def test_task_record_default_status_is_pending() -> None:
    task = TaskRecord(
        task_id="task_1",
        work_item_id="wi_1",
        capability="backend_engineering",
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )
    assert task.status == TaskStatus.PENDING
    assert task.retry_count == 0
    assert task.handoff_count == 0


def test_agent_output_confidence_bounds() -> None:
    with pytest.raises(ValidationError):
        AgentOutput(status=AgentRunStatus.COMPLETED, summary="done", confidence=1.5)


def test_agent_output_handoff_request_optional() -> None:
    out = AgentOutput(status=AgentRunStatus.NEEDS_HANDOFF, summary="blocked on schema")
    assert out.handoff_request is None
    out2 = AgentOutput(
        status=AgentRunStatus.NEEDS_HANDOFF,
        summary="need db schema first",
        handoff_request=HandoffRequest(
            requested_capability="database_engineering", reason="missing users table"
        ),
    )
    assert out2.handoff_request.requested_capability == "database_engineering"


def test_agent_input_round_trip() -> None:
    agent_input = AgentInput(
        run_id="run_1",
        task_id="task_1",
        capability="backend_engineering",
        assignment="Implement login endpoint",
        acceptance_criteria=AcceptanceCriteria(description="works", criteria=["200 OK"]),
        relevant_requirement_text="Users must be able to log in.",
        dependency_artifacts=[_artifact_ref()],
        workspace_root="/tmp/development-work",
        allowed_tools=["read_file", "write_file"],
        command_policy=["pytest"],
        remaining_budgets=RemainingBudgets(handoffs=3, retries=2, manager_iterations=20),
    )
    restored = AgentInput.model_validate_json(agent_input.model_dump_json())
    assert restored == agent_input


def test_artifact_manifest_entry_wraps_ref() -> None:
    entry = ArtifactManifestEntry(artifact=_artifact_ref(), description="generated router", tags=("backend",))
    assert entry.artifact.artifact_id == "artifact_1"


def test_new_workflow_state_is_valid_empty_run() -> None:
    state = new_workflow_state(run_id="run_1")
    assert state["run_id"] == "run_1"
    assert state["status"] == RunStatus.RUNNING
    assert state["task_ledger"] == []
    assert isinstance(state["token_usage"], UsageTotals)


def test_workflow_state_record_list_fields_use_add_reducer() -> None:
    hints = get_type_hints(WorkflowState, include_extras=True)
    for field in ("artifact_manifest", "decisions", "handoffs", "validation_results", "errors"):
        metadata = getattr(hints[field], "__metadata__", ())
        assert operator.add in metadata, f"{field} must use operator.add as its reducer"
