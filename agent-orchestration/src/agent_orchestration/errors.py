"""Stable error taxonomy for the orchestration platform.

Every caught exception surfaced to logging/telemetry must map to one of these
categories so local logs and Langfuse traces stay queryable across runs.
"""

from __future__ import annotations


class ErrorCategory:
    CONFIGURATION = "configuration_error"
    VALIDATION = "validation_error"
    PROVIDER = "provider_error"
    TOOL_POLICY = "tool_policy_violation"
    TOOL_EXECUTION = "tool_execution_error"
    WORKSPACE_SAFETY = "workspace_safety_violation"
    GRAPH_LIMIT = "graph_limit_exceeded"
    HANDOFF = "handoff_error"
    TELEMETRY = "telemetry_error"
    CAPABILITY_NOT_FOUND = "capability_not_found"
    UNKNOWN = "unknown_error"


class OrchestrationError(Exception):
    """Base class for all orchestration platform errors."""

    category: str = ErrorCategory.UNKNOWN

    def __init__(self, message: str, *, category: str | None = None) -> None:
        super().__init__(message)
        if category is not None:
            self.category = category


class ConfigurationError(OrchestrationError):
    category = ErrorCategory.CONFIGURATION


class ValidationFailedError(OrchestrationError):
    category = ErrorCategory.VALIDATION


class ProviderError(OrchestrationError):
    category = ErrorCategory.PROVIDER


class ToolPolicyViolation(OrchestrationError):
    category = ErrorCategory.TOOL_POLICY


class ToolExecutionError(OrchestrationError):
    category = ErrorCategory.TOOL_EXECUTION


class WorkspaceSafetyViolation(OrchestrationError):
    category = ErrorCategory.WORKSPACE_SAFETY


class GraphLimitExceeded(OrchestrationError):
    category = ErrorCategory.GRAPH_LIMIT


class HandoffError(OrchestrationError):
    category = ErrorCategory.HANDOFF


class TelemetryError(OrchestrationError):
    category = ErrorCategory.TELEMETRY


class CapabilityNotFoundError(OrchestrationError):
    category = ErrorCategory.CAPABILITY_NOT_FOUND
