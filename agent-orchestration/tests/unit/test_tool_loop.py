from __future__ import annotations

from pathlib import Path

import pytest

from agent_orchestration.agents.tool_loop import run_tool_loop
from agent_orchestration.artifacts.manifest_store import ArtifactStore
from agent_orchestration.contracts.agent_io import AgentInput, RemainingBudgets
from agent_orchestration.contracts.acceptance import AcceptanceCriteria
from agent_orchestration.contracts.enums import AgentRunStatus
from agent_orchestration.llm.fake import FakeProvider
from agent_orchestration.llm.provider import LLMRateLimitError, LLMTimeoutError
from agent_orchestration.observability.langfuse_client import Telemetry


def _agent_input(tmp_path: Path) -> AgentInput:
    return AgentInput(
        run_id="run_1",
        task_id="task_1",
        capability="backend_engineering",
        assignment="Implement login endpoint",
        acceptance_criteria=AcceptanceCriteria(description="works", criteria=["200 OK"]),
        relevant_requirement_text="Users must log in.",
        workspace_root=str(tmp_path),
        remaining_budgets=RemainingBudgets(handoffs=3, retries=2, manager_iterations=20),
    )


@pytest.mark.asyncio
async def test_provider_timeout_is_returned_as_failed_output_not_raised(tmp_path: Path) -> None:
    provider = FakeProvider(responses=[LLMTimeoutError("Nemotron request timed out")])
    output = await run_tool_loop(
        _agent_input(tmp_path),
        capability="backend_engineering",
        capability_prompt="You implement backend code.",
        provider=provider,
        telemetry=Telemetry(enabled=False),
        artifact_store=ArtifactStore(tmp_path / "artifacts"),
    )
    assert output.status == AgentRunStatus.FAILED
    assert "timed out" in output.summary
    assert output.confidence == 0.0


@pytest.mark.asyncio
async def test_provider_rate_limit_is_returned_as_failed_output_not_raised(tmp_path: Path) -> None:
    provider = FakeProvider(responses=[LLMRateLimitError("rate limited")])
    output = await run_tool_loop(
        _agent_input(tmp_path),
        capability="backend_engineering",
        capability_prompt="You implement backend code.",
        provider=provider,
        telemetry=Telemetry(enabled=False),
        artifact_store=ArtifactStore(tmp_path / "artifacts"),
    )
    assert output.status == AgentRunStatus.FAILED
    assert "rate limited" in output.summary
