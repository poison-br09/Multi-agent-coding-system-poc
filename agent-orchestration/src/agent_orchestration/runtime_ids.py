"""Run/trace/task ID generation.

Centralized so every ID in the platform is the same shape and prefix,
making it easy to grep logs and Langfuse traces by ID family.
"""

from __future__ import annotations

import uuid


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def new_run_id() -> str:
    return _new_id("run")


def new_task_id() -> str:
    return _new_id("task")


def new_artifact_id() -> str:
    return _new_id("artifact")


def new_handoff_id() -> str:
    return _new_id("handoff")


def new_decision_id() -> str:
    return _new_id("decision")


def new_validation_id() -> str:
    return _new_id("validation")


def new_error_id() -> str:
    return _new_id("error")
