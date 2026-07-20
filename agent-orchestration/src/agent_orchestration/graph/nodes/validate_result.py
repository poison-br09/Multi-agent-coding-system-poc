"""`validate_result` (handoff doc §7): check output schema, artifacts, tool
evidence, tests, and assignment acceptance criteria.

Objective checks only -- this node never decides retry/replan/handoff/block;
that holistic decision (which also needs to see `AgentOutput.status` and any
`handoff_request`) belongs to `manager_review`.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from agent_orchestration.contracts.enums import AgentRunStatus
from agent_orchestration.contracts.state import ValidationResult, WorkflowState
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.nodes._util import get_task, now_iso
from agent_orchestration.runtime_ids import new_validation_id

NodeFn = Callable[[WorkflowState], Awaitable[dict]]

MIN_CONFIDENCE = 0.3


def build(deps: GraphDeps) -> NodeFn:
    async def validate_result(state: WorkflowState) -> dict:
        task = get_task(state["task_ledger"], state["current_task_id"])
        assert task is not None
        output = task.last_agent_output
        assert output is not None

        checks = ["output_present"]
        failures: list[str] = []

        if output.status == AgentRunStatus.NEEDS_HANDOFF:
            # A handoff request is a legitimate, well-formed outcome, not a
            # validation failure -- manager_review handles it explicitly.
            checks.append("handoff_requested")
        elif output.status == AgentRunStatus.FAILED:
            checks.append("agent_reported_failure")
            failures.append(f"agent reported failure: {output.summary}")
        else:
            checks.append("confidence_threshold")
            if output.confidence < MIN_CONFIDENCE:
                failures.append(f"confidence {output.confidence} below threshold {MIN_CONFIDENCE}")

            for test in output.tests_run:
                checks.append(f"test_exit_code:{test.command}")
                if test.exit_code != 0:
                    failures.append(f"test command failed: {test.command} (exit {test.exit_code})")

            for command in output.commands_executed:
                checks.append(f"command_exit_code:{command.command}")
                if command.exit_code != 0:
                    failures.append(f"command failed: {command.command} (exit {command.exit_code})")

        validation = ValidationResult(
            validation_id=new_validation_id(),
            task_id=task.task_id,
            passed=not failures,
            checks=checks,
            failures=failures,
            created_at=now_iso(),
        )
        return {"validation_results": [validation]}

    return validate_result
