"""Work items and the task ledger the manager maintains (handoff doc §1, §7).

`WorkItem`s come out of `analyze_requirements`/`plan` and request a
*capability*, never a named agent. `TaskRecord`s are the ledger entries the
manager mutates across `dispatch` / `execute_agent` / `manager_review` cycles.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from agent_orchestration.contracts.acceptance import AcceptanceCriteria
from agent_orchestration.contracts.agent_io import AgentOutput
from agent_orchestration.contracts.enums import TaskStatus

__all__ = ["AcceptanceCriteria", "WorkItem", "TaskRecord", "Plan", "PlanValidationResult"]


class WorkItem(BaseModel):
    work_item_id: str
    title: str
    description: str
    capability: str = Field(description="requested capability, e.g. backend_engineering")
    requirement_file_ids: list[str] = Field(default_factory=list)
    depends_on: list[str] = Field(default_factory=list, description="work_item_ids this depends on")
    acceptance_criteria: AcceptanceCriteria


class TaskRecord(BaseModel):
    """One ledger entry tracked in `WorkflowState.task_ledger`."""

    task_id: str
    work_item_id: str
    capability: str
    status: TaskStatus = TaskStatus.PENDING
    parent_task_id: str | None = Field(
        default=None, description="set when this task was spawned by a bounded handoff"
    )
    assigned_agent_id: str | None = None
    retry_count: int = 0
    handoff_count: int = 0
    depends_on: list[str] = Field(default_factory=list, description="task_ids that must complete first")
    result_summary: str | None = None
    last_agent_output: AgentOutput | None = Field(
        default=None,
        description="transient working data: the most recent AgentOutput for this "
        "task, read by validate_result/manager_review then superseded on retry",
    )
    created_at: str
    updated_at: str


class Plan(BaseModel):
    work_items: list[WorkItem] = Field(default_factory=list)


class PlanValidationResult(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    task_count: int = 0
