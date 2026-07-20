"""JSON structured logging (handoff doc §15).

Phase 1 scope: formatter, handlers (console + rotating file), and the
contextvars used to stitch run/trace/task/agent identity into every record.
Langfuse correlation and full node-level context propagation are completed in
Phase 6 (observability wiring) once the graph exists to propagate through.
"""

from __future__ import annotations

import contextvars
import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Any

from pythonjsonlogger.json import JsonFormatter

_REQUIRED_FIELDS = (
    "timestamp",
    "level",
    "service",
    "environment",
    "run_id",
    "trace_id",
    "node",
    "task_id",
    "agent_id",
    "event",
    "status",
    "duration_ms",
    "iteration",
    "retry_count",
    "tool_name",
    "error_type",
    "message",
)

# Per-run/task/agent identity, set via `log_context(...)` and picked up by
# `ContextFilter` so callers don't have to thread these through every log call.
run_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("run_id", default=None)
trace_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("trace_id", default=None)
node_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("node", default=None)
task_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("task_id", default=None)
agent_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("agent_id", default=None)
iteration_var: contextvars.ContextVar[int | None] = contextvars.ContextVar("iteration", default=None)
retry_count_var: contextvars.ContextVar[int | None] = contextvars.ContextVar("retry_count", default=None)


class ContextFilter(logging.Filter):
    """Injects contextvar-backed identity fields into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = run_id_var.get()
        record.trace_id = trace_id_var.get()
        record.node = node_var.get()
        record.task_id = task_id_var.get()
        record.agent_id = agent_id_var.get()
        record.iteration = iteration_var.get()
        record.retry_count = retry_count_var.get()
        for field in ("event", "status", "duration_ms", "tool_name", "error_type"):
            if not hasattr(record, field):
                setattr(record, field, None)
        return True


class RequiredFieldsJsonFormatter(JsonFormatter):
    def __init__(self, *, service: str, environment: str, **kwargs: Any) -> None:
        super().__init__(fmt=list(_REQUIRED_FIELDS), timestamp=True, **kwargs)
        self._service = service
        self._environment = environment

    def add_fields(
        self,
        log_record: dict[str, Any],
        record: logging.LogRecord,
        message_dict: dict[str, Any],
    ) -> None:
        super().add_fields(log_record, record, message_dict)
        log_record["service"] = self._service
        log_record["environment"] = self._environment
        log_record["level"] = record.levelname
        log_record.setdefault("message", record.getMessage())


def configure_logging(
    *,
    service: str = "agent-orchestration",
    environment: str = "development",
    log_level: str = "INFO",
    logs_dir: Path | None = None,
) -> None:
    """Configure root logger with console + rotating file JSON handlers.

    Safe to call multiple times (e.g. across tests) -- clears prior handlers
    on the root logger before reattaching.
    """

    root = logging.getLogger()
    root.setLevel(log_level)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    formatter = RequiredFieldsJsonFormatter(service=service, environment=environment)
    context_filter = ContextFilter()

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(context_filter)
    root.addHandler(console_handler)

    if logs_dir is not None:
        logs_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            logs_dir / "agent-orchestration.log",
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(context_filter)
        root.addHandler(file_handler)


class log_context:
    """Context manager binding run/trace/node/task/agent identity for the block."""

    _VARS = {
        "run_id": run_id_var,
        "trace_id": trace_id_var,
        "node": node_var,
        "task_id": task_id_var,
        "agent_id": agent_id_var,
        "iteration": iteration_var,
        "retry_count": retry_count_var,
    }

    def __init__(self, **kwargs: Any) -> None:
        self._kwargs = kwargs
        self._tokens: dict[str, contextvars.Token] = {}

    def __enter__(self) -> "log_context":
        for key, value in self._kwargs.items():
            var = self._VARS[key]
            self._tokens[key] = var.set(value)
        return self

    def __exit__(self, *exc_info: object) -> None:
        for key, token in self._tokens.items():
            self._VARS[key].reset(token)
