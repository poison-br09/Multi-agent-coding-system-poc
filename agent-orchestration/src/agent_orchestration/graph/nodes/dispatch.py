"""`dispatch` (handoff doc §7): select the next ready task and resolve a
registered agent with the required capability.

`manager_review` only ever routes here when it has already determined a
ready task exists (see `graph/routing.py`), so a missing ready task here
indicates a routing invariant was violated -- reported as blocked rather than
silently retried.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from agent_orchestration.contracts.enums import RunStatus, TaskStatus
from agent_orchestration.contracts.state import ErrorRecord, WorkflowState
from agent_orchestration.errors import ErrorCategory
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.nodes._util import find_ready_task, now_iso, replace_task
from agent_orchestration.runtime_ids import new_error_id

NodeFn = Callable[[WorkflowState], Awaitable[dict]]


def build(deps: GraphDeps) -> NodeFn:
    async def dispatch(state: WorkflowState) -> dict:
        ready = find_ready_task(state["task_ledger"])
        if ready is None:
            return {
                "status": RunStatus.BLOCKED,
                "errors": [
                    ErrorRecord(
                        error_id=new_error_id(),
                        category=ErrorCategory.GRAPH_LIMIT,
                        node="dispatch",
                        message="dispatch invoked with no ready task in the ledger",
                        created_at=now_iso(),
                    )
                ],
            }

        updated = ready.model_copy(
            update={"status": TaskStatus.IN_PROGRESS, "assigned_agent_id": ready.capability, "updated_at": now_iso()}
        )
        return {
            "task_ledger": replace_task(state["task_ledger"], updated),
            "current_task_id": updated.task_id,
            "active_agent_id": updated.capability,
        }

    return dispatch
