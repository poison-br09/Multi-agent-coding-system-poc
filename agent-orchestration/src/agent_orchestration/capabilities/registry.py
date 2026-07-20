"""Capability-based agent resolution (handoff doc §9, §11, §21).

The planner and handoff-validation logic request a capability *string*. This
registry is the only place that maps a capability to a concrete agent
instance -- nothing else in the graph or in `agents/*` may import a specific
agent class by name for routing purposes.
"""

from __future__ import annotations

from collections.abc import Callable

from agent_orchestration.agents.base import BaseAgent
from agent_orchestration.errors import CapabilityNotFoundError

AgentFactory = Callable[[], BaseAgent]


class CapabilityRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, AgentFactory] = {}

    def register(self, capability: str, factory: AgentFactory) -> None:
        self._factories[capability] = factory

    def resolve(self, capability: str) -> BaseAgent:
        try:
            factory = self._factories[capability]
        except KeyError as exc:
            raise CapabilityNotFoundError(
                f"No agent registered for capability {capability!r}. "
                f"Available capabilities: {sorted(self._factories)}"
            ) from exc
        return factory()

    def has_capability(self, capability: str) -> bool:
        return capability in self._factories

    def available_capabilities(self) -> list[str]:
        return sorted(self._factories)
