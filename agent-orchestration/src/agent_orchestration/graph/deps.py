"""Dependency bundle injected into every graph node factory.

Nodes are built as `node_fn = some_node_module.build(deps)` closures rather
than importing global singletons, so tests can construct an isolated
`GraphDeps` (FakeProvider, temp workspace, disabled telemetry) per test.
"""

from __future__ import annotations

from dataclasses import dataclass

from agent_orchestration.artifacts.manifest_store import ArtifactStore
from agent_orchestration.capabilities.registry import CapabilityRegistry
from agent_orchestration.config.settings import Settings
from agent_orchestration.graph.limits import GraphLimits
from agent_orchestration.llm.provider import LLMProvider
from agent_orchestration.observability.langfuse_client import Telemetry


@dataclass
class GraphDeps:
    settings: Settings
    provider: LLMProvider
    registry: CapabilityRegistry
    artifact_store: ArtifactStore
    telemetry: Telemetry
    limits: GraphLimits
