"""`WorkflowState` (handoff doc §8) -- the single shared state threaded
through the parent LangGraph StateGraph.

A `TypedDict` (not a `BaseModel`) by design: LangGraph's reducer model expects
mutable mapping-like state where individual keys declare their own merge
behavior via `Annotated[..., reducer]`. Record-list fields that different
nodes/agents append to independently use `operator.add` so a node's partial
return only contributes new entries; fields the manager recomputes wholesale
each cycle (the task ledger, iteration count, status) use plain last-write-wins
semantics -- no reducer needed there.

Only structured, serializable data lives here. Raw command output or large
source text is written to disk and referenced via `ArtifactRef` (see
`contracts/artifacts.py`); nothing here should hold multi-KB blobs.
"""

from __future__ import annotations

import operator
from typing import Annotated, TypedDict

from pydantic import BaseModel, Field

from agent_orchestration.contracts.artifacts import ArtifactManifestEntry
from agent_orchestration.contracts.enums import AgentRunStatus, HandoffOutcome, RunStatus
from agent_orchestration.contracts.plan import TaskRecord, WorkItem


class RequirementFile(BaseModel):
    file_id: str
    path: str
    content_hash: str
    raw_text: str


class DecisionRecord(BaseModel):
    decision_id: str
    node: str
    task_id: str | None = None
    agent_id: str | None = None
    summary: str
    rationale: str = ""
    created_at: str


class HandoffRecord(BaseModel):
    handoff_id: str
    sender_task_id: str
    sender_agent_id: str
    requested_capability: str
    reason: str
    context_artifact_ids: list[str] = Field(default_factory=list)
    receiving_agent_id: str | None = None
    receiving_task_id: str | None = None
    started_at: str
    ended_at: str | None = None
    outcome: HandoffOutcome | None = None


class ValidationResult(BaseModel):
    validation_id: str
    task_id: str
    passed: bool
    checks: list[str] = Field(default_factory=list)
    failures: list[str] = Field(default_factory=list)
    created_at: str


class ErrorRecord(BaseModel):
    error_id: str
    category: str
    node: str | None = None
    task_id: str | None = None
    agent_id: str | None = None
    message: str
    created_at: str


class UsageTotals(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    model_calls: int = 0
    tool_calls: int = 0


class WorkflowState(TypedDict):
    run_id: str
    objective: str | None
    requirement_files: list[RequirementFile]
    work_items: list[WorkItem]
    task_ledger: list[TaskRecord]
    current_task_id: str | None
    active_agent_id: str | None
    artifact_manifest: Annotated[list[ArtifactManifestEntry], operator.add]
    decisions: Annotated[list[DecisionRecord], operator.add]
    handoffs: Annotated[list[HandoffRecord], operator.add]
    validation_results: Annotated[list[ValidationResult], operator.add]
    errors: Annotated[list[ErrorRecord], operator.add]
    iteration_count: int
    token_usage: UsageTotals
    status: RunStatus


def new_workflow_state(*, run_id: str) -> WorkflowState:
    """Construct an empty, valid initial state for a new run."""

    return WorkflowState(
        run_id=run_id,
        objective=None,
        requirement_files=[],
        work_items=[],
        task_ledger=[],
        current_task_id=None,
        active_agent_id=None,
        artifact_manifest=[],
        decisions=[],
        handoffs=[],
        validation_results=[],
        errors=[],
        iteration_count=0,
        token_usage=UsageTotals(),
        status=RunStatus.RUNNING,
    )


__all__ = [
    "AgentRunStatus",
    "DecisionRecord",
    "ErrorRecord",
    "HandoffRecord",
    "RequirementFile",
    "UsageTotals",
    "ValidationResult",
    "WorkflowState",
    "new_workflow_state",
]
