"""`analyze_requirements` (handoff doc §7): infer domains, relationships,
missing information, shared objective, and candidate dependencies -- purely
from requirement text, never from filenames or ticket IDs (§1 task-agnostic
intake).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from pydantic import BaseModel, Field

from agent_orchestration.contracts.enums import RunStatus
from agent_orchestration.contracts.state import DecisionRecord, ErrorRecord, WorkflowState
from agent_orchestration.errors import ProviderError
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.nodes._util import now_iso
from agent_orchestration.llm.provider import Message
from agent_orchestration.prompts import load_prompt
from agent_orchestration.runtime_ids import new_decision_id, new_error_id

NodeFn = Callable[[WorkflowState], Awaitable[dict]]


class RequirementsAnalysis(BaseModel):
    objective: str
    domain_notes: list[str] = Field(default_factory=list)


def _user_prompt(state: WorkflowState) -> str:
    sections = [f"### {rf.file_id}\n{rf.raw_text}" for rf in state["requirement_files"]]
    return "\n\n".join(sections)


def build(deps: GraphDeps) -> NodeFn:
    async def analyze_requirements(state: WorkflowState) -> dict:
        messages = [
            Message(role="system", content=load_prompt("analyze_requirements")),
            Message(role="user", content=_user_prompt(state)),
        ]
        with deps.telemetry.observation(
            name="analyze_requirements", as_type="generation", metadata={"run_id": state["run_id"]}
        ) as span:
            try:
                result = await deps.provider.generate(messages=messages, response_model=RequirementsAnalysis)
            except ProviderError as exc:
                span.update(output=str(exc), level="ERROR")
                return {
                    "status": RunStatus.FAILED,
                    "errors": [
                        ErrorRecord(
                            error_id=new_error_id(),
                            category=exc.category,
                            node="analyze_requirements",
                            message=f"LLM provider error: {exc}",
                            created_at=now_iso(),
                        )
                    ],
                }
            span.update(output=result.content)

        analysis = result.parsed
        assert isinstance(analysis, RequirementsAnalysis)

        decision = DecisionRecord(
            decision_id=new_decision_id(),
            node="analyze_requirements",
            summary=f"Inferred shared objective: {analysis.objective}",
            rationale="; ".join(analysis.domain_notes),
            created_at=now_iso(),
        )
        return {"objective": analysis.objective, "decisions": [decision]}

    return analyze_requirements
