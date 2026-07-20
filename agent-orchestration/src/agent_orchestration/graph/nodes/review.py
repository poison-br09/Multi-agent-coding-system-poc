"""`review` (handoff doc §7): run an independent code/security/integration/
requirement check over the produced artifacts, appropriate to what was
built -- distinct from the per-task `validate_result` check.

Routes to `finish` on pass, or back to `manager_review` (to decide on
remediation work) on failure -- per the doc's routing table.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from agent_orchestration.capabilities.definitions import CODE_REVIEW
from agent_orchestration.contracts.acceptance import AcceptanceCriteria
from agent_orchestration.contracts.agent_io import AgentInput, RemainingBudgets
from agent_orchestration.contracts.enums import AgentRunStatus
from agent_orchestration.contracts.state import ValidationResult, WorkflowState
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.nodes._util import now_iso
from agent_orchestration.runtime_ids import new_validation_id

NodeFn = Callable[[WorkflowState], Awaitable[dict]]

REVIEW_TASK_ID = "__review__"


def build(deps: GraphDeps) -> NodeFn:
    async def review(state: WorkflowState) -> dict:
        completed_summaries = "\n".join(
            f"- task {t.task_id} ({t.capability}): {t.result_summary or 'no summary'}"
            for t in state["task_ledger"]
        )
        agent_input = AgentInput(
            run_id=state["run_id"],
            task_id=REVIEW_TASK_ID,
            capability=CODE_REVIEW,
            assignment="Independently review all produced work for correctness, security, "
            "integration, and requirement compliance.",
            acceptance_criteria=AcceptanceCriteria(
                description="All completed tasks satisfy their stated acceptance criteria.",
                criteria=[t.result_summary or "" for t in state["task_ledger"]],
            ),
            relevant_requirement_text="\n\n".join(rf.raw_text for rf in state["requirement_files"]),
            workspace_root=str(deps.settings.development_work_dir),
            remaining_budgets=RemainingBudgets(
                handoffs=0, retries=0, manager_iterations=deps.limits.max_manager_iterations
            ),
        )

        agent = deps.registry.resolve(CODE_REVIEW)
        with deps.telemetry.observation(name="review", as_type="agent", metadata={"task_id": REVIEW_TASK_ID}) as span:
            output = await agent.run(agent_input)
            span.update(output=output.model_dump())

        passed = output.status == AgentRunStatus.COMPLETED
        validation = ValidationResult(
            validation_id=new_validation_id(),
            task_id=REVIEW_TASK_ID,
            passed=passed,
            checks=["independent_review"],
            failures=[] if passed else [output.summary, *output.unresolved_items],
            created_at=now_iso(),
        )
        return {"validation_results": [validation]}

    return review
