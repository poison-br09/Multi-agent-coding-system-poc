from __future__ import annotations

from agent_orchestration.errors import (
    ErrorCategory,
    OrchestrationError,
    ToolPolicyViolation,
    WorkspaceSafetyViolation,
)


def test_subclasses_default_to_their_category() -> None:
    assert ToolPolicyViolation("blocked").category == ErrorCategory.TOOL_POLICY
    assert WorkspaceSafetyViolation("escape").category == ErrorCategory.WORKSPACE_SAFETY


def test_category_override() -> None:
    err = OrchestrationError("custom", category=ErrorCategory.HANDOFF)
    assert err.category == ErrorCategory.HANDOFF


def test_base_error_defaults_to_unknown() -> None:
    assert OrchestrationError("oops").category == ErrorCategory.UNKNOWN
