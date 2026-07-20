from __future__ import annotations

from pathlib import Path

from agent_orchestration.artifacts.manifest_store import ArtifactStore


def test_store_and_read_round_trip(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    ref = store.store_text(kind="stdout", content="hello world", produced_by_task_id="task_1")
    assert ref.kind == "stdout"
    assert ref.size_bytes == len("hello world".encode("utf-8"))
    assert store.read_text(ref) == "hello world"


def test_each_store_call_gets_a_unique_artifact_id(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    ref1 = store.store_text(kind="stdout", content="a")
    ref2 = store.store_text(kind="stdout", content="b")
    assert ref1.artifact_id != ref2.artifact_id


def test_sha256_matches_content(tmp_path: Path) -> None:
    import hashlib

    store = ArtifactStore(tmp_path / "artifacts")
    ref = store.store_text(kind="report", content="payload")
    assert ref.sha256 == hashlib.sha256(b"payload").hexdigest()
