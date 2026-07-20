from __future__ import annotations

from pathlib import Path

import pytest

from agent_orchestration.capabilities.registry import CapabilityRegistry
from agent_orchestration.contracts.acceptance import AcceptanceCriteria
from agent_orchestration.contracts.agent_io import AgentOutput, HandoffRequest
from agent_orchestration.contracts.enums import AgentRunStatus, HandoffOutcome, RunStatus, TaskStatus
from agent_orchestration.contracts.plan import Plan, WorkItem
from agent_orchestration.errors import ErrorCategory
from agent_orchestration.graph.nodes.analyze_requirements import RequirementsAnalysis
from agent_orchestration.llm.provider import LLMTimeoutError

from .helpers import build_test_deps, register_scripted, run_graph, write_requirement_file


def _work_item(work_item_id: str = "wi_1", capability: str = "backend_engineering", depends_on: list[str] | None = None) -> WorkItem:
    return WorkItem(
        work_item_id=work_item_id,
        title="Implement login endpoint",
        description="Implement POST /login returning a session token.",
        capability=capability,
        requirement_file_ids=["AUTH-101"],
        depends_on=depends_on or [],
        acceptance_criteria=AcceptanceCriteria(description="Login works", criteria=["returns 200"]),
    )


def _analysis() -> RequirementsAnalysis:
    return RequirementsAnalysis(objective="Ship a working login flow", domain_notes=["backend"])


@pytest.mark.asyncio
async def test_happy_path_completes(tmp_workspace: dict[str, Path]) -> None:
    write_requirement_file(tmp_workspace, "AUTH-101", "Users must be able to log in.")

    registry = CapabilityRegistry()
    register_scripted(
        registry,
        "backend_engineering",
        [AgentOutput(status=AgentRunStatus.COMPLETED, summary="login endpoint implemented", confidence=0.9)],
    )
    register_scripted(
        registry, "code_review", [AgentOutput(status=AgentRunStatus.COMPLETED, summary="looks good", confidence=0.9)]
    )

    deps = build_test_deps(
        tmp_workspace,
        registry=registry,
        llm_responses=[_analysis(), Plan(work_items=[_work_item()])],
    )

    final_state = await run_graph(deps, run_id="run_happy")

    assert final_state["status"] == RunStatus.COMPLETED
    assert len(final_state["task_ledger"]) == 1
    assert final_state["task_ledger"][0].status == TaskStatus.COMPLETED


@pytest.mark.asyncio
async def test_retry_then_success(tmp_workspace: dict[str, Path]) -> None:
    write_requirement_file(tmp_workspace, "AUTH-101", "Users must be able to log in.")

    registry = CapabilityRegistry()
    register_scripted(
        registry,
        "backend_engineering",
        [
            AgentOutput(status=AgentRunStatus.FAILED, summary="build broke", confidence=0.9),
            AgentOutput(status=AgentRunStatus.COMPLETED, summary="fixed and working", confidence=0.9),
        ],
    )
    register_scripted(
        registry, "code_review", [AgentOutput(status=AgentRunStatus.COMPLETED, summary="looks good", confidence=0.9)]
    )

    deps = build_test_deps(
        tmp_workspace,
        registry=registry,
        llm_responses=[_analysis(), Plan(work_items=[_work_item()])],
        max_task_retries=2,
    )

    final_state = await run_graph(deps, run_id="run_retry")

    assert final_state["status"] == RunStatus.COMPLETED
    task = final_state["task_ledger"][0]
    assert task.status == TaskStatus.COMPLETED
    assert task.retry_count == 1


@pytest.mark.asyncio
async def test_handoff_creates_subtask_and_resumes(tmp_workspace: dict[str, Path]) -> None:
    write_requirement_file(tmp_workspace, "AUTH-101", "Users must be able to log in.")

    registry = CapabilityRegistry()
    register_scripted(
        registry,
        "backend_engineering",
        [
            AgentOutput(
                status=AgentRunStatus.NEEDS_HANDOFF,
                summary="need a users table before implementing login",
                handoff_request=HandoffRequest(
                    requested_capability="database_engineering", reason="missing users table"
                ),
            ),
            AgentOutput(status=AgentRunStatus.COMPLETED, summary="login endpoint implemented", confidence=0.9),
        ],
    )
    register_scripted(
        registry,
        "database_engineering",
        [AgentOutput(status=AgentRunStatus.COMPLETED, summary="users table created", confidence=0.9)],
    )
    register_scripted(
        registry, "code_review", [AgentOutput(status=AgentRunStatus.COMPLETED, summary="looks good", confidence=0.9)]
    )

    deps = build_test_deps(
        tmp_workspace,
        registry=registry,
        llm_responses=[_analysis(), Plan(work_items=[_work_item()])],
    )

    final_state = await run_graph(deps, run_id="run_handoff")

    assert final_state["status"] == RunStatus.COMPLETED
    assert len(final_state["task_ledger"]) == 2
    assert all(t.status == TaskStatus.COMPLETED for t in final_state["task_ledger"])
    assert len(final_state["handoffs"]) == 1
    assert final_state["handoffs"][0].outcome == HandoffOutcome.SUBTASK_ADDED
    assert final_state["handoffs"][0].requested_capability == "database_engineering"


@pytest.mark.asyncio
async def test_blocked_when_retries_exhausted(tmp_workspace: dict[str, Path]) -> None:
    write_requirement_file(tmp_workspace, "AUTH-101", "Users must be able to log in.")

    registry = CapabilityRegistry()
    register_scripted(
        registry,
        "backend_engineering",
        [AgentOutput(status=AgentRunStatus.FAILED, summary="always broken", confidence=0.9) for _ in range(3)],
    )

    deps = build_test_deps(
        tmp_workspace,
        registry=registry,
        llm_responses=[_analysis(), Plan(work_items=[_work_item()])],
        max_task_retries=1,
    )

    final_state = await run_graph(deps, run_id="run_blocked")

    assert final_state["status"] == RunStatus.BLOCKED
    task = final_state["task_ledger"][0]
    assert task.status == TaskStatus.FAILED
    assert task.retry_count == 1
    assert any(e.category == ErrorCategory.GRAPH_LIMIT for e in final_state["errors"])


@pytest.mark.asyncio
async def test_invalid_plan_blocks_before_dispatch(tmp_workspace: dict[str, Path]) -> None:
    write_requirement_file(tmp_workspace, "AUTH-101", "Users must be able to log in.")

    registry = CapabilityRegistry()  # deliberately empty -- no capability is registered

    deps = build_test_deps(
        tmp_workspace,
        registry=registry,
        llm_responses=[_analysis(), Plan(work_items=[_work_item(capability="unknown_capability")])],
    )

    final_state = await run_graph(deps, run_id="run_invalid_plan")

    assert final_state["status"] == RunStatus.BLOCKED
    assert any(v.task_id == "__plan__" and not v.passed for v in final_state["validation_results"])
    assert any("unknown_capability" in e.message for e in final_state["errors"])


@pytest.mark.asyncio
async def test_review_failure_triggers_replan_then_finishes(tmp_workspace: dict[str, Path]) -> None:
    write_requirement_file(tmp_workspace, "AUTH-101", "Users must be able to log in.")

    registry = CapabilityRegistry()
    register_scripted(
        registry,
        "backend_engineering",
        [AgentOutput(status=AgentRunStatus.COMPLETED, summary="login endpoint implemented", confidence=0.9)],
    )
    register_scripted(
        registry,
        "test_engineering",
        [AgentOutput(status=AgentRunStatus.COMPLETED, summary="added missing tests", confidence=0.9)],
    )
    register_scripted(
        registry,
        "code_review",
        [
            AgentOutput(status=AgentRunStatus.FAILED, summary="missing test coverage", unresolved_items=["add tests"]),
            AgentOutput(status=AgentRunStatus.COMPLETED, summary="now looks good", confidence=0.9),
        ],
    )

    remediation_item = _work_item(work_item_id="wi_tests", capability="test_engineering")
    deps = build_test_deps(
        tmp_workspace,
        registry=registry,
        llm_responses=[
            _analysis(),
            Plan(work_items=[_work_item()]),
            Plan(work_items=[_work_item(), remediation_item]),
        ],
    )

    final_state = await run_graph(deps, run_id="run_review_failure")

    assert final_state["status"] == RunStatus.COMPLETED
    assert len(final_state["task_ledger"]) == 2
    assert all(t.status == TaskStatus.COMPLETED for t in final_state["task_ledger"])
    review_validations = [v for v in final_state["validation_results"] if v.task_id == "__review__"]
    assert len(review_validations) == 2
    assert review_validations[0].passed is False
    assert review_validations[-1].passed is True


@pytest.mark.asyncio
async def test_max_iteration_termination(tmp_workspace: dict[str, Path]) -> None:
    write_requirement_file(tmp_workspace, "AUTH-101", "Users must be able to log in.")

    registry = CapabilityRegistry()
    register_scripted(
        registry,
        "backend_engineering",
        [AgentOutput(status=AgentRunStatus.FAILED, summary="always broken", confidence=0.9) for _ in range(10)],
    )

    deps = build_test_deps(
        tmp_workspace,
        registry=registry,
        llm_responses=[_analysis(), Plan(work_items=[_work_item()])],
        max_manager_iterations=2,
        max_task_retries=10,
    )

    final_state = await run_graph(deps, run_id="run_max_iter")

    assert final_state["status"] == RunStatus.BLOCKED
    assert final_state["iteration_count"] >= 2
    assert any("max manager iterations" in e.message for e in final_state["errors"])


@pytest.mark.asyncio
async def test_provider_failure_during_analyze_requirements_fails_gracefully(
    tmp_workspace: dict[str, Path],
) -> None:
    write_requirement_file(tmp_workspace, "AUTH-101", "Users must be able to log in.")

    registry = CapabilityRegistry()
    deps = build_test_deps(
        tmp_workspace,
        registry=registry,
        llm_responses=[LLMTimeoutError("Nemotron request timed out")],
    )

    final_state = await run_graph(deps, run_id="run_analyze_provider_failure")

    assert final_state["status"] == RunStatus.FAILED
    assert final_state["objective"] is None
    assert any(e.category == ErrorCategory.PROVIDER for e in final_state["errors"])


@pytest.mark.asyncio
async def test_provider_failure_during_plan_fails_gracefully(tmp_workspace: dict[str, Path]) -> None:
    write_requirement_file(tmp_workspace, "AUTH-101", "Users must be able to log in.")

    registry = CapabilityRegistry()
    deps = build_test_deps(
        tmp_workspace,
        registry=registry,
        llm_responses=[_analysis(), LLMTimeoutError("Nemotron request timed out")],
    )

    final_state = await run_graph(deps, run_id="run_plan_provider_failure")

    assert final_state["status"] == RunStatus.FAILED
    assert final_state["task_ledger"] == []
    assert any(e.category == ErrorCategory.PROVIDER for e in final_state["errors"])
