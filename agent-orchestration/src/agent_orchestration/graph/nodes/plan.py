"""`plan` (handoff doc §7): create or revise a structured task ledger using
capabilities and acceptance criteria -- requesting capabilities, never named
agents (§1 capability-based routing).

Re-entrant: on a replan, work items already backed by a task keep their
existing `TaskRecord` (and its progress/history) -- only newly introduced
work items get a fresh task.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from agent_orchestration.contracts.enums import RunStatus
from agent_orchestration.contracts.plan import Plan, TaskRecord
from agent_orchestration.contracts.state import ErrorRecord, WorkflowState
from agent_orchestration.errors import ProviderError
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.nodes._util import now_iso
from agent_orchestration.llm.provider import Message
from agent_orchestration.prompts import load_prompt
from agent_orchestration.runtime_ids import new_error_id, new_task_id

NodeFn = Callable[[WorkflowState], Awaitable[dict]]


def _user_prompt(state: WorkflowState, allowed_capabilities: list[str]) -> str:
    requirement_text = "\n\n".join(f"### {rf.file_id}\n{rf.raw_text}" for rf in state["requirement_files"])
    existing = "\n".join(f"- {t.work_item_id} ({t.capability}): {t.status}" for t in state["task_ledger"])
    review_findings = [v for v in state["validation_results"] if v.task_id == "__review__" and not v.passed]
    review_section = ""
    if review_findings:
        failures = "\n".join(f"- {failure}" for failure in review_findings[-1].failures)
        review_section = (
            "\n\nAn independent review of the completed work found issues that must be "
            f"addressed with new or revised work items:\n{failures}"
        )
    return (
        f"Shared objective: {state['objective']}\n\n"
        f"Allowed capabilities: {', '.join(allowed_capabilities)}\n\n"
        f"Requirement text:\n{requirement_text}\n\n"
        f"Existing task ledger (preserve these work_item_ids if still relevant):\n{existing or '(none yet)'}"
        f"{review_section}"
    )


def build(deps: GraphDeps) -> NodeFn:
    async def plan(state: WorkflowState) -> dict:
        allowed_capabilities = deps.registry.available_capabilities()
        messages = [
            Message(role="system", content=load_prompt("plan")),
            Message(role="user", content=_user_prompt(state, allowed_capabilities)),
        ]
        with deps.telemetry.observation(
            name="plan", as_type="generation", metadata={"run_id": state["run_id"]}
        ) as span:
            try:
                result = await deps.provider.generate(messages=messages, response_model=Plan)
            except ProviderError as exc:
                span.update(output=str(exc), level="ERROR")
                return {
                    "status": RunStatus.FAILED,
                    "errors": [
                        ErrorRecord(
                            error_id=new_error_id(),
                            category=exc.category,
                            node="plan",
                            message=f"LLM provider error: {exc}",
                            created_at=now_iso(),
                        )
                    ],
                }
            span.update(output=result.content)

        new_plan = result.parsed
        assert isinstance(new_plan, Plan)

        existing_by_work_item = {t.work_item_id: t for t in state["task_ledger"]}
        work_item_to_task_id = {t.work_item_id: t.task_id for t in state["task_ledger"]}

        now = now_iso()
        new_tasks: list[TaskRecord] = []
        for work_item in new_plan.work_items:
            if work_item.work_item_id in existing_by_work_item:
                continue
            task_id = new_task_id()
            work_item_to_task_id[work_item.work_item_id] = task_id
            new_tasks.append(
                TaskRecord(
                    task_id=task_id,
                    work_item_id=work_item.work_item_id,
                    capability=work_item.capability,
                    created_at=now,
                    updated_at=now,
                )
            )

        # Second pass: now that every work item has a task_id, translate
        # work-item dependency references into task_id references.
        resolved_new_tasks = []
        for task, work_item in zip(
            new_tasks, [wi for wi in new_plan.work_items if wi.work_item_id not in existing_by_work_item]
        ):
            depends_on_task_ids = [
                work_item_to_task_id[dep]
                for dep in work_item.depends_on
                if dep in work_item_to_task_id
            ]
            resolved_new_tasks.append(task.model_copy(update={"depends_on": depends_on_task_ids}))

        return {
            "work_items": new_plan.work_items,
            "task_ledger": state["task_ledger"] + resolved_new_tasks,
        }

    return plan

