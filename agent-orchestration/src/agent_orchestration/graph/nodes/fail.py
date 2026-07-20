"""`fail` (handoff doc §7): persist a controlled failure report with
recovery guidance. Reached only via an explicit routing decision (invalid
plan, blocked task, exhausted budget, or unreadable requirements) -- the
workflow never lands here by falling through silently.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable

from agent_orchestration.contracts.enums import RunStatus
from agent_orchestration.contracts.state import WorkflowState
from agent_orchestration.graph.deps import GraphDeps

NodeFn = Callable[[WorkflowState], Awaitable[dict]]


def build(deps: GraphDeps) -> NodeFn:
    async def fail(state: WorkflowState) -> dict:
        final_status = state["status"] if state["status"] in (RunStatus.BLOCKED, RunStatus.FAILED) else RunStatus.FAILED

        report = {
            "run_id": state["run_id"],
            "status": final_status.value,
            "errors": [
                {
                    "error_id": e.error_id,
                    "category": e.category,
                    "node": e.node,
                    "task_id": e.task_id,
                    "message": e.message,
                }
                for e in state["errors"]
            ],
            "task_ledger": [
                {"task_id": t.task_id, "capability": t.capability, "status": t.status.value}
                for t in state["task_ledger"]
            ],
            "recovery_guidance": (
                "Review the errors above. Common causes: an unregistered capability in the "
                "generated plan, a requirements directory that is empty or unreadable, a task "
                "that exhausted its retry/handoff budget, or the run reaching "
                "MAX_MANAGER_ITERATIONS. Fix the underlying requirement/config issue and start "
                "a new run -- this run's state is preserved in its checkpoint database for "
                "inspection."
            ),
        }

        deps.artifact_store.store_text(kind="failure_report", content=json.dumps(report, indent=2))
        deps.telemetry.flush()

        return {"status": final_status}

    return fail
