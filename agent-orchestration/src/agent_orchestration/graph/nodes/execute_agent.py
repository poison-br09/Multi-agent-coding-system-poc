"""`execute_agent` (handoff doc §7, §10): run the selected specialist with
bounded context and approved tools.

Builds a least-context `AgentInput` (only this task's assignment, its
dependency artifacts, and its own remaining budgets -- never the full run
history) and stores the resulting `AgentOutput` on the task record for
`validate_result`/`manager_review` to inspect.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from agent_orchestration.contracts.agent_io import AgentInput, RemainingBudgets
from agent_orchestration.contracts.artifacts import ArtifactManifestEntry
from agent_orchestration.contracts.state import WorkflowState
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.nodes._util import get_task, now_iso, replace_task
from agent_orchestration.tools.command_policy import DEFAULT_ALLOWED_COMMANDS

NodeFn = Callable[[WorkflowState], Awaitable[dict]]

DEFAULT_ALLOWED_TOOLS = ["read_file", "write_file", "list_dir", "search", "patch_file", "execute_command"]


def _find_work_item(state: WorkflowState, work_item_id: str):
    return next((wi for wi in state["work_items"] if wi.work_item_id == work_item_id), None)


def _relevant_requirement_text(state: WorkflowState, requirement_file_ids: list[str]) -> str:
    files = state["requirement_files"]
    if requirement_file_ids:
        files = [f for f in files if f.file_id in requirement_file_ids]
    return "\n\n".join(f"### {f.file_id}\n{f.raw_text}" for f in files)


def build(deps: GraphDeps) -> NodeFn:
    async def execute_agent(state: WorkflowState) -> dict:
        task = get_task(state["task_ledger"], state["current_task_id"])
        assert task is not None
        work_item = _find_work_item(state, task.work_item_id)
        assert work_item is not None

        dependency_artifacts = [
            entry.artifact
            for entry in state["artifact_manifest"]
            if entry.artifact.produced_by_task_id in task.depends_on
        ]

        agent_input = AgentInput(
            run_id=state["run_id"],
            task_id=task.task_id,
            capability=task.capability,
            assignment=work_item.description,
            acceptance_criteria=work_item.acceptance_criteria,
            relevant_requirement_text=_relevant_requirement_text(state, work_item.requirement_file_ids),
            dependency_artifacts=dependency_artifacts,
            workspace_root=str(deps.settings.development_work_dir),
            allowed_tools=list(DEFAULT_ALLOWED_TOOLS),
            command_policy=sorted(DEFAULT_ALLOWED_COMMANDS),
            remaining_budgets=RemainingBudgets(
                handoffs=max(0, deps.limits.max_handoffs_per_task - task.handoff_count),
                retries=max(0, deps.limits.max_task_retries - task.retry_count),
                manager_iterations=max(0, deps.limits.max_manager_iterations - state["iteration_count"]),
            ),
        )

        agent = deps.registry.resolve(task.capability)
        with deps.telemetry.observation(
            name="execute_agent",
            as_type="agent",
            metadata={"capability": task.capability, "task_id": task.task_id},
        ) as span:
            output = await agent.run(agent_input)
            span.update(output=output.model_dump())

        updated_task = task.model_copy(update={"last_agent_output": output, "updated_at": now_iso()})

        new_manifest_entries = [
            ArtifactManifestEntry(artifact=ref, description=f"produced by task {task.task_id}")
            for ref in output.artifacts_created_or_modified
        ]

        return {
            "task_ledger": replace_task(state["task_ledger"], updated_task),
            "artifact_manifest": new_manifest_entries,
        }

    return execute_agent
