"""The agent contract (handoff doc §10): `AgentInput` in, `AgentOutput` out.

Every specialist -- stub or real -- implements `agents.base.BaseAgent.run`
against exactly these two shapes. Nothing else crosses the manager/specialist
boundary; this is what "structured state over transcript sharing" (§21) means
in code.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from agent_orchestration.contracts.acceptance import AcceptanceCriteria
from agent_orchestration.contracts.artifacts import ArtifactRef
from agent_orchestration.contracts.enums import AgentRunStatus


class CommandExecutionRecord(BaseModel):
    command: str
    working_directory: str
    exit_code: int
    duration_ms: int
    stdout_artifact_id: str | None = None
    stderr_artifact_id: str | None = None


class TestRunResult(BaseModel):
    command: str
    exit_code: int
    passed: int = 0
    failed: int = 0
    summary: str = ""
    report_artifact_id: str | None = None


class HandoffRequest(BaseModel):
    requested_capability: str
    reason: str
    context_artifact_ids: list[str] = Field(default_factory=list)
    required_context: str = ""


class RemainingBudgets(BaseModel):
    handoffs: int
    retries: int
    manager_iterations: int
    token_budget: int | None = None
    time_seconds: int | None = None


class AgentInput(BaseModel):
    run_id: str
    task_id: str
    capability: str
    assignment: str
    acceptance_criteria: AcceptanceCriteria
    relevant_requirement_text: str
    dependency_artifacts: list[ArtifactRef] = Field(default_factory=list)
    workspace_root: str = Field(description="approved development-work root, absolute path")
    allowed_tools: list[str] = Field(default_factory=list)
    command_policy: list[str] = Field(
        default_factory=list, description="allowlisted command families, e.g. pytest, npm test"
    )
    remaining_budgets: RemainingBudgets


class AgentOutput(BaseModel):
    status: AgentRunStatus
    summary: str
    decisions: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    artifacts_created_or_modified: list[ArtifactRef] = Field(default_factory=list)
    commands_executed: list[CommandExecutionRecord] = Field(default_factory=list)
    tests_run: list[TestRunResult] = Field(default_factory=list)
    handoff_request: HandoffRequest | None = None
    unresolved_items: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
