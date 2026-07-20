"""Status enums shared across state, plan, and agent contracts."""

from __future__ import annotations

from enum import StrEnum


class RunStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"


class TaskStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"


class AgentRunStatus(StrEnum):
    """Terminal status a specialist reports in `AgentOutput` (handoff doc §10)."""

    COMPLETED = "completed"
    BLOCKED = "blocked"
    NEEDS_HANDOFF = "needs_handoff"
    FAILED = "failed"


class HandoffOutcome(StrEnum):
    ROUTED = "routed"
    SUBTASK_ADDED = "subtask_added"
    REJECTED = "rejected"
    CIRCULAR_REJECTED = "circular_rejected"


class ManagerDecision(StrEnum):
    """Outcome of `manager_review` (handoff doc §7 routing table).

    The POC has no interactive human-in-the-loop channel (non-goal §2:
    "Replacing human approval ... operations" is out of scope), so the
    doc's "escalate" outcome is realized as a controlled `BLOCKED`
    termination via the `fail` node rather than an interactive pause.
    """

    COMPLETE = "complete"
    CONTINUE = "continue"
    RETRY = "retry"
    REPLAN = "replan"
    HANDOFF = "handoff"
    BLOCKED = "blocked"
