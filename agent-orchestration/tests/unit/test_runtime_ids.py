from __future__ import annotations

from agent_orchestration.runtime_ids import new_artifact_id, new_handoff_id, new_run_id, new_task_id


def test_ids_are_prefixed_and_unique() -> None:
    a, b = new_run_id(), new_run_id()
    assert a != b
    assert a.startswith("run_")
    assert new_task_id().startswith("task_")
    assert new_artifact_id().startswith("artifact_")
    assert new_handoff_id().startswith("handoff_")
