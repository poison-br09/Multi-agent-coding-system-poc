"""Langfuse Cloud tracing (handoff doc §14).

`Telemetry` is the single seam the rest of the platform talks to -- one root
trace per run, child observations for nodes/agents/tools/generations. Every
entry/exit is wrapped so a Langfuse outage degrades to a warning log line,
never a failed run ("telemetry failure must not corrupt the development
result").

Node/agent/tool instrumentation is wired at the graph-construction seam in
`graph/state_graph.py` (Phase 8) -- individual nodes never import this
module directly.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Literal

from agent_orchestration.config.settings import Settings
from agent_orchestration.observability.sanitize import sanitize_value

logger = logging.getLogger(__name__)

ObservationType = Literal[
    "span", "agent", "tool", "chain", "retriever", "evaluator", "guardrail", "generation"
]


class _NullObservation:
    """No-op stand-in used when telemetry is disabled or has failed."""

    def update(self, **kwargs: Any) -> "_NullObservation":
        return self


class Telemetry:
    def __init__(self, *, enabled: bool, client: Any | None = None, service: str = "agent-orchestration") -> None:
        self._enabled = enabled
        self._client = client
        self._service = service

    @property
    def enabled(self) -> bool:
        return self._enabled

    @classmethod
    def from_settings(cls, settings: Settings) -> "Telemetry":
        if not settings.langfuse_enabled:
            return cls(enabled=False, service=settings.service_name)

        try:
            from langfuse import Langfuse

            client = Langfuse(
                public_key=settings.langfuse_public_key,
                secret_key=settings.langfuse_secret_key,
                host=settings.langfuse_host,
            )
        except Exception:
            logger.warning(
                "Langfuse client construction failed; continuing without tracing",
                exc_info=True,
                extra={"event": "telemetry_init_failed", "error_type": "telemetry_error"},
            )
            return cls(enabled=False, service=settings.service_name)

        return cls(enabled=True, client=client, service=settings.service_name)

    @contextmanager
    def observation(
        self,
        *,
        name: str,
        as_type: ObservationType = "span",
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Iterator[Any]:
        """Context manager for one node/agent/tool/generation span.

        Yields a Langfuse observation handle (or a no-op stand-in) with a
        `.update(...)` method. Only telemetry-layer failures (constructing or
        tearing down the span) are swallowed and logged -- an exception
        raised by the caller's own code *inside* the `with` block always
        propagates unchanged, so tracing outages never mask a real node or
        agent failure.
        """

        if not self._enabled or self._client is None:
            yield _NullObservation()
            return

        sanitized_metadata = sanitize_value(metadata or {})
        try:
            cm = self._client.start_as_current_observation(
                name=name, as_type=as_type, metadata=sanitized_metadata, **kwargs
            )
            span = cm.__enter__()
        except Exception:
            logger.warning(
                "Langfuse span start failed; continuing without tracing for this observation",
                exc_info=True,
                extra={"event": "telemetry_span_failed", "error_type": "telemetry_error", "tool_name": name},
            )
            yield _NullObservation()
            return

        try:
            yield span
        except BaseException:
            try:
                cm.__exit__(*sys.exc_info())
            except Exception:
                logger.warning(
                    "Langfuse span exit failed while handling an active exception",
                    exc_info=True,
                    extra={"event": "telemetry_span_failed", "error_type": "telemetry_error", "tool_name": name},
                )
            raise
        else:
            try:
                cm.__exit__(None, None, None)
            except Exception:
                logger.warning(
                    "Langfuse span exit failed",
                    exc_info=True,
                    extra={"event": "telemetry_span_failed", "error_type": "telemetry_error", "tool_name": name},
                )

    def flush(self) -> None:
        if not self._enabled or self._client is None:
            return
        try:
            self._client.flush()
        except Exception:
            logger.warning(
                "Langfuse flush failed",
                exc_info=True,
                extra={"event": "telemetry_flush_failed", "error_type": "telemetry_error"},
            )
