"""Conditional-edge functions (handoff doc §7 routing table).

Each function is a pure read of `WorkflowState` -- never node internals --
so routing stays a single, testable seam independent of how any node
computed its update.
"""

from __future__ import annotations

from typing import Literal

from agent_orchestration.contracts.enums import RunStatus
from agent_orchestration.contracts.state import WorkflowState
from agent_orchestration.graph.nodes._util import all_tasks_terminal


def route_after_load_requirements(state: WorkflowState) -> Literal["analyze_requirements", "fail"]:
    return "fail" if state["status"] == RunStatus.FAILED else "analyze_requirements"


def route_after_analyze_requirements(state: WorkflowState) -> Literal["plan", "fail"]:
    """A provider failure here (e.g. a Nemotron timeout) sets `status` to
    `FAILED` and must not silently fall through to `plan` with no objective."""

    return "fail" if state["status"] == RunStatus.FAILED else "plan"


def route_after_plan(state: WorkflowState) -> Literal["validate_plan", "fail"]:
    """Same guard as `route_after_analyze_requirements`, for `plan`'s own
    provider call -- including on a replan re-entry after `review`."""

    return "fail" if state["status"] == RunStatus.FAILED else "validate_plan"


def route_after_validate_plan(state: WorkflowState) -> Literal["dispatch", "fail"]:
    return "fail" if state["status"] == RunStatus.BLOCKED else "dispatch"


def route_after_manager_review(state: WorkflowState) -> Literal["dispatch", "review", "fail"]:
    if state["status"] == RunStatus.BLOCKED:
        return "fail"
    if all_tasks_terminal(state["task_ledger"]):
        return "review"
    return "dispatch"


def route_after_review(state: WorkflowState) -> Literal["finish", "plan"]:
    """On failure, routes to `plan` (dynamic replanning, §1) rather than
    `manager_review`: `manager_review` decides the fate of *the task
    `current_task_id` points at* using its `last_agent_output`, which by
    this point is stale (it belongs to whichever task last ran before
    `review`, not to the review finding itself). Re-planning based on the
    review's findings is both simpler and correct; `manager_review`'s
    per-task retry/handoff logic doesn't apply to a whole-run review
    finding.
    """

    review_results = [v for v in state["validation_results"] if v.task_id == "__review__"]
    passed = review_results[-1].passed if review_results else False
    return "finish" if passed else "plan"
