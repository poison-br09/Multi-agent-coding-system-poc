from __future__ import annotations

import json
import logging
from pathlib import Path

from agent_orchestration.observability.logging_setup import configure_logging, log_context


def test_log_record_contains_required_fields(tmp_path: Path, capsys) -> None:
    configure_logging(service="svc", environment="test", logs_dir=tmp_path)
    logger = logging.getLogger("orchestration-test")

    with log_context(run_id="run_1", trace_id="trace_1", node="dispatch", task_id="task_1", agent_id="agent_1", iteration=2, retry_count=0):
        logger.info("dispatching task", extra={"event": "dispatch", "status": "ok", "duration_ms": 5})

    out = capsys.readouterr().out.strip().splitlines()[-1]
    record = json.loads(out)

    for field in (
        "timestamp", "level", "service", "environment", "run_id", "trace_id",
        "node", "task_id", "agent_id", "event", "status", "duration_ms",
        "iteration", "retry_count", "tool_name", "error_type", "message",
    ):
        assert field in record

    assert record["run_id"] == "run_1"
    assert record["node"] == "dispatch"
    assert record["iteration"] == 2
    assert record["service"] == "svc"
    assert record["environment"] == "test"


def test_log_context_resets_after_block(tmp_path: Path, capsys) -> None:
    configure_logging(service="svc", environment="test", logs_dir=tmp_path)
    logger = logging.getLogger("orchestration-test-2")

    with log_context(run_id="run_2", trace_id=None, node=None, task_id=None, agent_id=None, iteration=None, retry_count=None):
        pass

    logger.info("outside context", extra={"event": "e", "status": "ok", "duration_ms": 1})
    out = capsys.readouterr().out.strip().splitlines()[-1]
    record = json.loads(out)
    assert record["run_id"] is None
