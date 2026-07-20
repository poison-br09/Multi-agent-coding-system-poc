"""`manager_review` (handoff doc §7, §11): update the ledger and decide
complete, retry, replan, handoff, or blocked -- the one place per cycle that
increments `iteration_count` and enforces the global iteration limit.

This is also where handoff requests are validated (doc §11): checks whether
an existing task already covers the requested capability, otherwise adds a
bounded subtask, rejects on exhausted handoff budget, and rejects circular
handoffs using task/capability lineage.

The decision itself is never stashed anywhere -- `graph/routing.py` derives
it purely from the returned `status`/`task_ledger`, since CONTINUE, RETRY,
and HANDOFF all route to the same place (`dispatch`); only COMPLETE (all
tasks terminal) and BLOCKED (status) diverge.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from agent_orchestration.contracts.enums import AgentRunStatus, HandoffOutcome, RunStatus, TaskStatus
from agent_orchestration.contracts.plan import TaskRecord
from agent_orchestration.contracts.state import ErrorRecord, HandoffRecord, WorkflowState
from agent_orchestration.errors import ErrorCategory
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.limits import find_open_task_for_capability, is_circular_handoff
from agent_orchestration.graph.nodes._util import (
    get_task,
    latest_validation_for_task,
    now_iso,
    replace_task,
)
from agent_orchestration.runtime_ids import new_error_id, new_handoff_id, new_task_id

NodeFn = Callable[[WorkflowState], Awaitable[dict]]


def build(deps: GraphDeps) -> NodeFn:
    async def manager_review(state: WorkflowState) -> dict:
        iteration_count = state["iteration_count"] + 1

        if deps.limits.iteration_limit_reached(iteration_count):
            return {
                "iteration_count": iteration_count,
                "status": RunStatus.BLOCKED,
                "errors": [
                    ErrorRecord(
                        error_id=new_error_id(),
                        category=ErrorCategory.GRAPH_LIMIT,
                        node="manager_review",
                        message=f"max manager iterations ({deps.limits.max_manager_iterations}) reached",
                        created_at=now_iso(),
                    )
                ],
            }

        task = get_task(state["task_ledger"], state["current_task_id"])
        assert task is not None
        output = task.last_agent_output
        assert output is not None

        if output.status == AgentRunStatus.NEEDS_HANDOFF and output.handoff_request is not None:
            update = _handle_handoff(state, task, deps)
            update["iteration_count"] = iteration_count
            return update

        validation = latest_validation_for_task(state["validation_results"], task.task_id)
        passed = validation.passed if validation is not None else output.status == AgentRunStatus.COMPLETED

        if passed:
            completed_task = task.model_copy(
                update={
                    "status": TaskStatus.COMPLETED,
                    "result_summary": output.summary,
                    "updated_at": now_iso(),
                }
            )
            ledger = replace_task(state["task_ledger"], completed_task)
            return {"task_ledger": ledger, "iteration_count": iteration_count}

        if deps.limits.retries_exhausted(task):
            failed_task = task.model_copy(
                update={"status": TaskStatus.FAILED, "result_summary": output.summary, "updated_at": now_iso()}
            )
            ledger = replace_task(state["task_ledger"], failed_task)
            failures = "; ".join(validation.failures) if validation else output.summary
            return {
                "task_ledger": ledger,
                "iteration_count": iteration_count,
                "status": RunStatus.BLOCKED,
                "errors": [
                    ErrorRecord(
                        error_id=new_error_id(),
                        category=ErrorCategory.GRAPH_LIMIT,
                        node="manager_review",
                        task_id=task.task_id,
                        message=f"retries exhausted for task {task.task_id}: {failures}",
                        created_at=now_iso(),
                    )
                ],
            }

        retried_task = task.model_copy(
            update={"status": TaskStatus.PENDING, "retry_count": task.retry_count + 1, "updated_at": now_iso()}
        )
        return {"task_ledger": replace_task(state["task_ledger"], retried_task), "iteration_count": iteration_count}

    return manager_review


def _handle_handoff(state: WorkflowState, task: TaskRecord, deps: GraphDeps) -> dict:
    handoff_request = task.last_agent_output.handoff_request
    now = now_iso()

    if deps.limits.handoffs_exhausted(task):
        blocked_task = task.model_copy(update={"status": TaskStatus.FAILED, "updated_at": now})
        record = HandoffRecord(
            handoff_id=new_handoff_id(),
            sender_task_id=task.task_id,
            sender_agent_id=task.capability,
            requested_capability=handoff_request.requested_capability,
            reason=handoff_request.reason,
            context_artifact_ids=handoff_request.context_artifact_ids,
            started_at=now,
            ended_at=now,
            outcome=HandoffOutcome.REJECTED,
        )
        return {
            "task_ledger": replace_task(state["task_ledger"], blocked_task),
            "handoffs": [record],
            "status": RunStatus.BLOCKED,
            "errors": [
                ErrorRecord(
                    error_id=new_error_id(),
                    category=ErrorCategory.HANDOFF,
                    node="manager_review",
                    task_id=task.task_id,
                    message=f"handoff budget exhausted for task {task.task_id}",
                    created_at=now,
                )
            ],
        }

    if is_circular_handoff(
        sender_task_id=task.task_id,
        requested_capability=handoff_request.requested_capability,
        task_ledger=state["task_ledger"],
    ):
        blocked_task = task.model_copy(update={"status": TaskStatus.FAILED, "updated_at": now})
        record = HandoffRecord(
            handoff_id=new_handoff_id(),
            sender_task_id=task.task_id,
            sender_agent_id=task.capability,
            requested_capability=handoff_request.requested_capability,
            reason=handoff_request.reason,
            context_artifact_ids=handoff_request.context_artifact_ids,
            started_at=now,
            ended_at=now,
            outcome=HandoffOutcome.CIRCULAR_REJECTED,
        )
        return {
            "task_ledger": replace_task(state["task_ledger"], blocked_task),
            "handoffs": [record],
            "status": RunStatus.BLOCKED,
            "errors": [
                ErrorRecord(
                    error_id=new_error_id(),
                    category=ErrorCategory.HANDOFF,
                    node="manager_review",
                    task_id=task.task_id,
                    message=f"circular handoff rejected for task {task.task_id} "
                    f"requesting {handoff_request.requested_capability}",
                    created_at=now,
                )
            ],
        }

    existing = find_open_task_for_capability(
        handoff_request.requested_capability, state["task_ledger"], exclude_task_id=task.task_id
    )
    if existing is not None:
        target_task_id = existing.task_id
        outcome = HandoffOutcome.ROUTED
        new_tasks: list[TaskRecord] = []
    else:
        target_task_id = new_task_id()
        outcome = HandoffOutcome.SUBTASK_ADDED
        new_tasks = [
            TaskRecord(
                task_id=target_task_id,
                work_item_id=task.work_item_id,
                capability=handoff_request.requested_capability,
                parent_task_id=task.task_id,
                created_at=now,
                updated_at=now,
            )
        ]

    sender_task = task.model_copy(
        update={
            "status": TaskStatus.PENDING,
            "handoff_count": task.handoff_count + 1,
            "depends_on": [*task.depends_on, target_task_id],
            "updated_at": now,
        }
    )
    ledger = replace_task(state["task_ledger"], sender_task) + new_tasks
    record = HandoffRecord(
        handoff_id=new_handoff_id(),
        sender_task_id=task.task_id,
        sender_agent_id=task.capability,
        requested_capability=handoff_request.requested_capability,
        reason=handoff_request.reason,
        context_artifact_ids=handoff_request.context_artifact_ids,
        receiving_task_id=target_task_id,
        started_at=now,
        ended_at=now,
        outcome=outcome,
    )
    return {"task_ledger": ledger, "handoffs": [record]}
