"""Turns raw tool output into `ArtifactRef`-backed contract objects
(handoff doc §10, §12) -- the seam between the tool runtime and the
`AgentOutput.commands_executed` / `tests_run` fields agents return.
"""

from __future__ import annotations

from agent_orchestration.artifacts.manifest_store import ArtifactStore
from agent_orchestration.contracts.agent_io import CommandExecutionRecord
from agent_orchestration.tools.exec_tool import ExecutionEvidence


def persist_command_evidence(
    store: ArtifactStore,
    evidence: ExecutionEvidence,
    *,
    task_id: str | None = None,
    agent_id: str | None = None,
) -> CommandExecutionRecord:
    stdout_ref = store.store_text(
        kind="stdout",
        content=evidence.stdout,
        produced_by_task_id=task_id,
        produced_by_agent_id=agent_id,
    )
    stderr_ref = store.store_text(
        kind="stderr",
        content=evidence.stderr,
        produced_by_task_id=task_id,
        produced_by_agent_id=agent_id,
    )
    return CommandExecutionRecord(
        command=evidence.command,
        working_directory=evidence.working_directory,
        exit_code=evidence.exit_code,
        duration_ms=evidence.duration_ms,
        stdout_artifact_id=stdout_ref.artifact_id,
        stderr_artifact_id=stderr_ref.artifact_id,
    )
