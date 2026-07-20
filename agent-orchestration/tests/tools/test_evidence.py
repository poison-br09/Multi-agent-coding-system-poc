from __future__ import annotations

from pathlib import Path

from agent_orchestration.artifacts.manifest_store import ArtifactStore
from agent_orchestration.tools.evidence import persist_command_evidence
from agent_orchestration.tools.exec_tool import run_command


def test_persist_command_evidence_writes_artifacts_and_record(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    evidence = run_command(["python3", "-c", "print('out'); import sys; print('err', file=sys.stderr)"], workspace_root=tmp_path)

    record = persist_command_evidence(store, evidence, task_id="task_1", agent_id="agent_1")

    assert record.exit_code == 0
    assert record.stdout_artifact_id is not None
    assert record.stderr_artifact_id is not None

    stdout_ref = next(
        p for p in (tmp_path / "artifacts" / "stdout").iterdir() if record.stdout_artifact_id in p.name
    )
    assert "out" in stdout_ref.read_text()
