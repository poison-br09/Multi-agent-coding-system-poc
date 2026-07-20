"""Wires the default capability set into a fresh registry.

The single place that imports every concrete agent module -- `registry.py`
itself stays ignorant of specific agents so it can't form an import cycle
with them.
"""

from __future__ import annotations

from agent_orchestration.agents.backend_engineering import BackendEngineeringAgent
from agent_orchestration.agents.code_review import CodeReviewAgent
from agent_orchestration.agents.database_engineering import DatabaseEngineeringAgent
from agent_orchestration.agents.documentation import DocumentationAgent
from agent_orchestration.agents.frontend_engineering import FrontendEngineeringAgent
from agent_orchestration.agents.requirements_analysis import RequirementsAnalysisAgent
from agent_orchestration.agents.test_engineering import TestEngineeringAgent
from agent_orchestration.artifacts.manifest_store import ArtifactStore
from agent_orchestration.capabilities.registry import CapabilityRegistry
from agent_orchestration.llm.provider import LLMProvider
from agent_orchestration.observability.langfuse_client import Telemetry

_AGENT_CLASSES = (
    RequirementsAnalysisAgent,
    DatabaseEngineeringAgent,
    BackendEngineeringAgent,
    FrontendEngineeringAgent,
    TestEngineeringAgent,
    CodeReviewAgent,
    DocumentationAgent,
)


def build_default_registry(
    *, provider: LLMProvider, telemetry: Telemetry, artifact_store: ArtifactStore
) -> CapabilityRegistry:
    registry = CapabilityRegistry()
    for agent_class in _AGENT_CLASSES:
        registry.register(
            agent_class.capability,
            lambda cls=agent_class: cls(provider=provider, telemetry=telemetry, artifact_store=artifact_store),
        )
    return registry
