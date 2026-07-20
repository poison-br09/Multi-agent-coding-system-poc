"""Artifact references (handoff doc §8: "stored as artifacts with references
rather than repeatedly copied into the graph state").

Large content -- source files, command stdout/stderr, test reports -- is
written to disk by `artifacts/manifest_store.py` (Phase 5+) and represented
in `WorkflowState` only by these lightweight, serializable references.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ArtifactRef(BaseModel):
    """A pointer to content stored outside the graph state."""

    model_config = ConfigDict(frozen=True)

    artifact_id: str
    kind: str = Field(description="e.g. source_file, stdout, stderr, test_report, diff")
    path: str = Field(description="path relative to development-work/ or the run's artifact store")
    sha256: str | None = None
    size_bytes: int | None = None
    created_at: str = Field(description="ISO 8601 timestamp")
    produced_by_task_id: str | None = None
    produced_by_agent_id: str | None = None


class ArtifactManifestEntry(BaseModel):
    """One row of the final artifact manifest included in the completion report."""

    model_config = ConfigDict(frozen=True)

    artifact: ArtifactRef
    description: str = ""
    tags: tuple[str, ...] = ()
