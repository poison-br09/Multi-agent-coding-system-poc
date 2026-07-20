"""Handoff/retry/iteration limits and circular-handoff detection
(handoff doc §11): "Default limits: maximum 3 handoffs per task, maximum 2
retries per task, maximum 20 total manager iterations ... When limits are
reached, the workflow terminates as blocked ... it must not silently
continue."
"""

from __future__ import annotations

from dataclasses import dataclass

from agent_orchestration.config.settings import Settings
from agent_orchestration.contracts.enums import TaskStatus
from agent_orchestration.contracts.plan import TaskRecord


@dataclass(frozen=True)
class GraphLimits:
    max_manager_iterations: int
    max_task_retries: int
    max_handoffs_per_task: int

    @classmethod
    def from_settings(cls, settings: Settings) -> "GraphLimits":
        return cls(
            max_manager_iterations=settings.max_manager_iterations,
            max_task_retries=settings.max_task_retries,
            max_handoffs_per_task=settings.max_handoffs_per_task,
        )

    def iteration_limit_reached(self, iteration_count: int) -> bool:
        return iteration_count >= self.max_manager_iterations

    def retries_exhausted(self, task: TaskRecord) -> bool:
        return task.retry_count >= self.max_task_retries

    def handoffs_exhausted(self, task: TaskRecord) -> bool:
        return task.handoff_count >= self.max_handoffs_per_task


def task_lineage_ids(task_id: str, task_ledger: list[TaskRecord]) -> set[str]:
    """The chain of task_ids from `task_id` back through its handoff-spawned
    ancestors (via `parent_task_id`)."""

    by_id = {task.task_id: task for task in task_ledger}
    lineage: set[str] = set()
    current: str | None = task_id
    while current is not None and current in by_id and current not in lineage:
        lineage.add(current)
        current = by_id[current].parent_task_id
    return lineage


def is_circular_handoff(
    *, sender_task_id: str, requested_capability: str, task_ledger: list[TaskRecord]
) -> bool:
    """A handoff is circular if the requested capability already appears
    somewhere in the sender task's own lineage -- i.e. it would hand work
    back to a capability that is already an ancestor of this task chain.
    """

    lineage = task_lineage_ids(sender_task_id, task_ledger)
    by_id = {task.task_id: task for task in task_ledger}
    capabilities_in_lineage = {by_id[tid].capability for tid in lineage}
    return requested_capability in capabilities_in_lineage


def find_open_task_for_capability(
    capability: str, task_ledger: list[TaskRecord], *, exclude_task_id: str
) -> TaskRecord | None:
    """An existing non-terminal task already covering `capability`, so a
    handoff can be routed to it instead of spawning a duplicate subtask."""

    for task in task_ledger:
        if task.task_id == exclude_task_id:
            continue
        if task.capability != capability:
            continue
        if task.status in (TaskStatus.PENDING, TaskStatus.READY, TaskStatus.IN_PROGRESS):
            return task
    return None
