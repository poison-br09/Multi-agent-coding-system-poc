"""`finish` (handoff doc §7, §20): write the final summary -- task outcomes,
artifact manifest, test evidence, unresolved issues, and trace references --
then terminate. This is the completion-report deliverable from §20.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable

from agent_orchestration.contracts.enums import RunStatus
from agent_orchestration.contracts.state import WorkflowState
from agent_orchestration.graph.deps import GraphDeps

NodeFn = Callable[[WorkflowState], Awaitable[dict]]


def build(deps: GraphDeps) -> NodeFn:
    async def finish(state: WorkflowState) -> dict:
        report = {
            "run_id": state["run_id"],
            "objective": state["objective"],
            "status": RunStatus.COMPLETED.value,
            "tasks": [
                {
                    "task_id": t.task_id,
                    "work_item_id": t.work_item_id,
                    "capability": t.capability,
                    "status": t.status.value,
                    "retry_count": t.retry_count,
                    "handoff_count": t.handoff_count,
                    "result_summary": t.result_summary,
                }
                for t in state["task_ledger"]
            ],
            "artifact_manifest": [
                {"artifact_id": e.artifact.artifact_id, "kind": e.artifact.kind, "path": e.artifact.path}
                for e in state["artifact_manifest"]
            ],
            "handoffs": [
                {
                    "handoff_id": h.handoff_id,
                    "sender_task_id": h.sender_task_id,
                    "requested_capability": h.requested_capability,
                    "outcome": h.outcome.value if h.outcome else None,
                }
                for h in state["handoffs"]
            ],
            "unresolved_items": [
                item
                for t in state["task_ledger"]
                if t.last_agent_output is not None
                for item in t.last_agent_output.unresolved_items
            ],
            "iteration_count": state["iteration_count"],
            "token_usage": state["token_usage"].model_dump(),
        }

        deps.artifact_store.store_text(kind="completion_report", content=json.dumps(report, indent=2))
        deps.telemetry.flush()

        return {"status": RunStatus.COMPLETED}

    return finish
