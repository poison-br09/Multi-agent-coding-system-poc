"""Filesystem-backed artifact storage (handoff doc §8, §12).

Large content -- file writes, command stdout/stderr, test reports -- is
persisted here and represented in `WorkflowState`/`AgentOutput` only by the
returned `ArtifactRef`. One `ArtifactStore` is created per run, rooted under
`runs/<run_id>/artifacts/`.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from agent_orchestration.contracts.artifacts import ArtifactRef
from agent_orchestration.runtime_ids import new_artifact_id


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self._root = root
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    def store_text(
        self,
        *,
        kind: str,
        content: str,
        produced_by_task_id: str | None = None,
        produced_by_agent_id: str | None = None,
    ) -> ArtifactRef:
        artifact_id = new_artifact_id()
        data = content.encode("utf-8")
        rel_path = Path(kind) / f"{artifact_id}.txt"
        full_path = self._root / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_bytes(data)

        return ArtifactRef(
            artifact_id=artifact_id,
            kind=kind,
            path=str(rel_path),
            sha256=hashlib.sha256(data).hexdigest(),
            size_bytes=len(data),
            created_at=datetime.now(UTC).isoformat(),
            produced_by_task_id=produced_by_task_id,
            produced_by_agent_id=produced_by_agent_id,
        )

    def read_text(self, artifact: ArtifactRef) -> str:
        return (self._root / artifact.path).read_text(encoding="utf-8")
