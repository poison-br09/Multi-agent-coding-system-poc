"""The shared LLM+tool loop every capability agent runs (handoff doc §10,
§12): the LLM picks one bounded action per step (read/write/patch/list/
search/execute_command/finish) via structured output; the loop executes it
through the tool runtime and feeds the observation back for the next step.

One engine, seven system prompts (`agents/<capability>.py`) -- this is what
keeps the platform capability-driven rather than growing seven bespoke
agentic loops that could each drift in tool-safety behavior.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field

from agent_orchestration.artifacts.manifest_store import ArtifactStore
from agent_orchestration.contracts.agent_io import (
    AgentInput,
    AgentOutput,
    CommandExecutionRecord,
    HandoffRequest,
    TestRunResult,
)
from agent_orchestration.contracts.artifacts import ArtifactRef
from agent_orchestration.contracts.enums import AgentRunStatus
from agent_orchestration.errors import OrchestrationError, ProviderError
from agent_orchestration.graph.nodes._util import now_iso
from agent_orchestration.llm.provider import LLMProvider, Message
from agent_orchestration.observability.langfuse_client import Telemetry
from agent_orchestration.prompts import load_prompt
from agent_orchestration.runtime_ids import new_artifact_id
from agent_orchestration.tools.command_policy import DEFAULT_ALLOWED_COMMANDS
from agent_orchestration.tools.evidence import persist_command_evidence
from agent_orchestration.tools.exec_tool import run_command
from agent_orchestration.tools.fs_tools import ReadOnlyFsTools, WriteEnabledFsTools

MAX_STEPS = 8
_TEST_COMMAND_MARKERS = ("pytest", "test")


class ReadFileAction(BaseModel):
    action: Literal["read_file"] = "read_file"
    path: str


class WriteFileAction(BaseModel):
    action: Literal["write_file"] = "write_file"
    path: str
    content: str


class PatchFileAction(BaseModel):
    action: Literal["patch_file"] = "patch_file"
    path: str
    old_text: str
    new_text: str


class ListDirAction(BaseModel):
    action: Literal["list_dir"] = "list_dir"
    path: str = "."


class SearchAction(BaseModel):
    action: Literal["search"] = "search"
    pattern: str
    path: str = "."


class ExecuteCommandAction(BaseModel):
    action: Literal["execute_command"] = "execute_command"
    argv: list[str]
    relative_cwd: str = "."


class FinishAction(BaseModel):
    action: Literal["finish"] = "finish"
    status: Literal["completed", "blocked", "needs_handoff", "failed"]
    summary: str
    confidence: float = Field(ge=0.0, le=1.0, default=0.7)
    unresolved_items: list[str] = Field(default_factory=list)
    handoff_capability: str | None = None
    handoff_reason: str | None = None


AgentStep = Annotated[
    Union[
        ReadFileAction, WriteFileAction, PatchFileAction, ListDirAction,
        SearchAction, ExecuteCommandAction, FinishAction,
    ],
    Field(discriminator="action"),
]


class AgentStepEnvelope(BaseModel):
    thought: str = ""
    step: AgentStep


def _system_prompt(capability_prompt: str) -> str:
    common = load_prompt("tool_loop_common").format(allowed_commands=", ".join(sorted(DEFAULT_ALLOWED_COMMANDS)))
    return f"{capability_prompt}\n\n{common}"


def _user_prompt(agent_input: AgentInput, transcript: list[tuple[AgentStep, str]]) -> str:
    dependency_text = "\n".join(f"- {ref.kind} at {ref.path} (task {ref.produced_by_task_id})" for ref in agent_input.dependency_artifacts)
    history = "\n\n".join(
        f"Step {i + 1}: {step.action}\nObservation: {observation}" for i, (step, observation) in enumerate(transcript)
    )
    return (
        f"Assignment: {agent_input.assignment}\n\n"
        f"Acceptance criteria: {agent_input.acceptance_criteria.description}\n"
        f"- " + "\n- ".join(agent_input.acceptance_criteria.criteria) + "\n\n"
        f"Relevant requirement text:\n{agent_input.relevant_requirement_text}\n\n"
        f"Dependency artifacts:\n{dependency_text or '(none)'}\n\n"
        f"Remaining budgets: {agent_input.remaining_budgets.model_dump()}\n\n"
        f"Progress so far:\n{history or '(nothing yet)'}"
    )


def _artifact_ref_for_write(*, path: str, content: str, agent_input: AgentInput, capability: str) -> ArtifactRef:
    data = content.encode("utf-8")
    return ArtifactRef(
        artifact_id=new_artifact_id(),
        kind="source_file",
        path=path,
        sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
        created_at=now_iso(),
        produced_by_task_id=agent_input.task_id,
        produced_by_agent_id=capability,
    )


async def run_tool_loop(
    agent_input: AgentInput,
    *,
    capability: str,
    capability_prompt: str,
    provider: LLMProvider,
    telemetry: Telemetry,
    artifact_store: ArtifactStore,
    max_steps: int = MAX_STEPS,
) -> AgentOutput:
    workspace_root = Path(agent_input.workspace_root)
    read_tools = ReadOnlyFsTools(workspace_root)
    write_tools = WriteEnabledFsTools(workspace_root)

    transcript: list[tuple[AgentStep, str]] = []
    artifacts: list[ArtifactRef] = []
    commands_executed: list[CommandExecutionRecord] = []
    tests_run: list[TestRunResult] = []

    for _ in range(max_steps):
        messages = [
            Message(role="system", content=_system_prompt(capability_prompt)),
            Message(role="user", content=_user_prompt(agent_input, transcript)),
        ]
        with telemetry.observation(
            name="tool_loop_step",
            as_type="generation",
            metadata={"capability": capability, "task_id": agent_input.task_id},
        ) as span:
            try:
                result = await provider.generate(messages=messages, response_model=AgentStepEnvelope)
            except ProviderError as exc:
                span.update(output=str(exc), level="ERROR")
                return AgentOutput(
                    status=AgentRunStatus.FAILED,
                    summary=f"LLM provider error during tool loop: {exc}",
                    artifacts_created_or_modified=artifacts,
                    commands_executed=commands_executed,
                    tests_run=tests_run,
                    unresolved_items=[f"provider error: {exc}"],
                    confidence=0.0,
                )
            span.update(output=result.content)

        step = result.parsed.step
        assert step is not None

        if isinstance(step, FinishAction):
            handoff_request = None
            if step.status == "needs_handoff" and step.handoff_capability:
                handoff_request = HandoffRequest(
                    requested_capability=step.handoff_capability,
                    reason=step.handoff_reason or step.summary,
                )
            return AgentOutput(
                status=AgentRunStatus(step.status),
                summary=step.summary,
                artifacts_created_or_modified=artifacts,
                commands_executed=commands_executed,
                tests_run=tests_run,
                handoff_request=handoff_request,
                unresolved_items=step.unresolved_items,
                confidence=step.confidence,
            )

        observation = _execute_step(
            step,
            read_tools=read_tools,
            write_tools=write_tools,
            agent_input=agent_input,
            capability=capability,
            artifact_store=artifact_store,
            artifacts=artifacts,
            commands_executed=commands_executed,
            tests_run=tests_run,
        )
        transcript.append((step, observation))

    return AgentOutput(
        status=AgentRunStatus.FAILED,
        summary=f"exceeded the {max_steps}-step tool-loop budget without finishing",
        artifacts_created_or_modified=artifacts,
        commands_executed=commands_executed,
        tests_run=tests_run,
        unresolved_items=["tool-loop step budget exhausted"],
        confidence=0.1,
    )


def _execute_step(
    step: AgentStep,
    *,
    read_tools: ReadOnlyFsTools,
    write_tools: WriteEnabledFsTools,
    agent_input: AgentInput,
    capability: str,
    artifact_store: ArtifactStore,
    artifacts: list[ArtifactRef],
    commands_executed: list[CommandExecutionRecord],
    tests_run: list[TestRunResult],
) -> str:
    try:
        if isinstance(step, ReadFileAction):
            return read_tools.read_file(step.path)

        if isinstance(step, WriteFileAction):
            write_tools.write_file(step.path, step.content)
            artifacts.append(
                _artifact_ref_for_write(
                    path=step.path, content=step.content, agent_input=agent_input, capability=capability
                )
            )
            return f"wrote {len(step.content)} bytes to {step.path}"

        if isinstance(step, PatchFileAction):
            write_tools.patch_file(step.path, step.old_text, step.new_text)
            new_content = write_tools.read_file(step.path)
            artifacts.append(
                _artifact_ref_for_write(
                    path=step.path, content=new_content, agent_input=agent_input, capability=capability
                )
            )
            return f"patched {step.path}"

        if isinstance(step, ListDirAction):
            return ", ".join(read_tools.list_dir(step.path)) or "(empty directory)"

        if isinstance(step, SearchAction):
            return ", ".join(read_tools.search(step.pattern, step.path)) or "(no matches)"

        if isinstance(step, ExecuteCommandAction):
            evidence = run_command(
                step.argv,
                workspace_root=read_tools.workspace_root,
                relative_cwd=step.relative_cwd,
            )
            record = persist_command_evidence(
                artifact_store, evidence, task_id=agent_input.task_id, agent_id=capability
            )
            commands_executed.append(record)
            if any(marker in token for token in step.argv for marker in _TEST_COMMAND_MARKERS):
                tests_run.append(
                    TestRunResult(
                        command=record.command,
                        exit_code=record.exit_code,
                        summary=evidence.stdout[-2000:],
                    )
                )
            return f"exit_code={evidence.exit_code}\nstdout:\n{evidence.stdout}\nstderr:\n{evidence.stderr}"

        raise AssertionError(f"unhandled action type: {step!r}")
    except OrchestrationError as exc:
        return f"error: {exc}"
