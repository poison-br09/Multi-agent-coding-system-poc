"""`validate_plan` (handoff doc §7, §11): enforce schema, task count, allowed
capabilities, dependency validity, budgets, and loop limits before any work
is dispatched.

Pure validation -- no LLM call. The doc's routing outcome is "dispatch or
human_review"; since the POC has no interactive human-review channel (see
`contracts.enums.ManagerDecision`), an invalid plan routes to a controlled
`BLOCKED` termination via the `fail` node instead.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from agent_orchestration.contracts.enums import RunStatus
from agent_orchestration.contracts.state import ErrorRecord, ValidationResult, WorkflowState
from agent_orchestration.errors import ErrorCategory
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.nodes._util import now_iso
from agent_orchestration.runtime_ids import new_error_id, new_validation_id

NodeFn = Callable[[WorkflowState], Awaitable[dict]]

MAX_TASK_COUNT = 200


def _find_cycle(work_items: list) -> bool:
    graph = {wi.work_item_id: wi.depends_on for wi in work_items}
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> bool:
        if node in visiting:
            return True
        if node in visited:
            return False
        visiting.add(node)
        for dep in graph.get(node, []):
            if dep in graph and visit(dep):
                return True
        visiting.discard(node)
        visited.add(node)
        return False

    return any(visit(node) for node in graph)


def build(deps: GraphDeps) -> NodeFn:
    async def validate_plan(state: WorkflowState) -> dict:
        errors: list[str] = []
        work_item_ids = {wi.work_item_id for wi in state["work_items"]}

        for work_item in state["work_items"]:
            if not deps.registry.has_capability(work_item.capability):
                errors.append(
                    f"work item {work_item.work_item_id!r} requests unknown capability "
                    f"{work_item.capability!r}"
                )
            for dep in work_item.depends_on:
                if dep not in work_item_ids:
                    errors.append(
                        f"work item {work_item.work_item_id!r} depends on unknown work item {dep!r}"
                    )

        if _find_cycle(state["work_items"]):
            errors.append("dependency cycle detected among work items")

        if len(state["task_ledger"]) > MAX_TASK_COUNT:
            errors.append(f"task ledger exceeds maximum task count ({MAX_TASK_COUNT})")

        if deps.limits.iteration_limit_reached(state["iteration_count"]):
            errors.append(f"max manager iterations ({deps.limits.max_manager_iterations}) reached")

        valid = not errors
        validation = ValidationResult(
            validation_id=new_validation_id(),
            task_id="__plan__",
            passed=valid,
            checks=["capabilities", "dependencies", "cycles", "task_count", "iteration_limit"],
            failures=errors,
            created_at=now_iso(),
        )

        update: dict = {"validation_results": [validation]}
        if not valid:
            update["status"] = RunStatus.BLOCKED
            update["errors"] = [
                ErrorRecord(
                    error_id=new_error_id(),
                    category=ErrorCategory.VALIDATION,
                    node="validate_plan",
                    message="; ".join(errors),
                    created_at=now_iso(),
                )
            ]
        return update

    return validate_plan
