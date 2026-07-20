"""Small helpers shared across node implementations. Not a node itself --
kept private (`_util`) so it's never mistaken for one of the 11 graph nodes.
"""

from __future__ import annotations

from datetime import UTC, datetime

from agent_orchestration.contracts.enums import TaskStatus
from agent_orchestration.contracts.plan import TaskRecord


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def get_task(task_ledger: list[TaskRecord], task_id: str | None) -> TaskRecord | None:
    if task_id is None:
        return None
    return next((t for t in task_ledger if t.task_id == task_id), None)


def replace_task(task_ledger: list[TaskRecord], updated: TaskRecord) -> list[TaskRecord]:
    return [updated if t.task_id == updated.task_id else t for t in task_ledger]


def find_ready_task(task_ledger: list[TaskRecord]) -> TaskRecord | None:
    """First PENDING task whose dependencies are all COMPLETED."""

    completed_ids = {t.task_id for t in task_ledger if t.status == TaskStatus.COMPLETED}
    for task in task_ledger:
        if task.status != TaskStatus.PENDING:
            continue
        if all(dep in completed_ids for dep in task.depends_on):
            return task
    return None


def all_tasks_terminal(task_ledger: list[TaskRecord]) -> bool:
    return all(t.status in (TaskStatus.COMPLETED, TaskStatus.FAILED) for t in task_ledger)


def any_task_failed(task_ledger: list[TaskRecord]) -> bool:
    return any(t.status == TaskStatus.FAILED for t in task_ledger)


def latest_validation_for_task(validation_results: list, task_id: str):
    matches = [v for v in validation_results if v.task_id == task_id]
    return matches[-1] if matches else None
