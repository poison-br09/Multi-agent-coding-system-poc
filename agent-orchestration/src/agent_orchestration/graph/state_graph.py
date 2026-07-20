"""Builds the parent LangGraph `StateGraph` (handoff doc §7).

One parent graph; all transitions -- including whatever a specialist does
internally -- return through this graph so state, limits, and observability
stay centralized (§7: "all transitions must return through the
manager/runtime").

This is also the single seam where node execution is wrapped for telemetry
and logging context (§14, §15) -- individual nodes never import
`Telemetry`/`logging_setup` directly for this purpose.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from agent_orchestration.contracts.state import WorkflowState
from agent_orchestration.graph import routing
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.nodes import (
    analyze_requirements,
    dispatch,
    execute_agent,
    fail,
    finish,
    load_requirements,
    manager_review,
    plan,
    review,
    validate_plan,
    validate_result,
)
from agent_orchestration.observability.logging_setup import log_context

logger = logging.getLogger(__name__)

NodeFn = Callable[[WorkflowState], Awaitable[dict]]


def _instrument(name: str, node_fn: NodeFn, deps: GraphDeps) -> NodeFn:
    async def wrapped(state: WorkflowState) -> dict:
        with log_context(
            run_id=state["run_id"],
            node=name,
            task_id=state.get("current_task_id"),
            agent_id=state.get("active_agent_id"),
            iteration=state["iteration_count"],
        ):
            with deps.telemetry.observation(
                name=name, as_type="span", metadata={"run_id": state["run_id"]}
            ) as span:
                logger.info("node started", extra={"event": "node_started", "status": "running"})
                result = await node_fn(state)
                logger.info("node finished", extra={"event": "node_finished", "status": "ok"})
                span.update(output={"updated_keys": sorted(result.keys())})
                return result

    return wrapped


def build_graph(deps: GraphDeps) -> StateGraph:
    builder = StateGraph(WorkflowState)

    node_modules = {
        "load_requirements": load_requirements,
        "analyze_requirements": analyze_requirements,
        "plan": plan,
        "validate_plan": validate_plan,
        "dispatch": dispatch,
        "execute_agent": execute_agent,
        "validate_result": validate_result,
        "manager_review": manager_review,
        "review": review,
        "finish": finish,
        "fail": fail,
    }
    for name, module in node_modules.items():
        builder.add_node(name, _instrument(name, module.build(deps), deps))

    builder.add_edge(START, "load_requirements")
    builder.add_conditional_edges(
        "load_requirements",
        routing.route_after_load_requirements,
        {"analyze_requirements": "analyze_requirements", "fail": "fail"},
    )
    builder.add_conditional_edges(
        "analyze_requirements",
        routing.route_after_analyze_requirements,
        {"plan": "plan", "fail": "fail"},
    )
    builder.add_conditional_edges(
        "plan", routing.route_after_plan, {"validate_plan": "validate_plan", "fail": "fail"}
    )
    builder.add_conditional_edges(
        "validate_plan", routing.route_after_validate_plan, {"dispatch": "dispatch", "fail": "fail"}
    )
    builder.add_edge("dispatch", "execute_agent")
    builder.add_edge("execute_agent", "validate_result")
    builder.add_edge("validate_result", "manager_review")
    builder.add_conditional_edges(
        "manager_review",
        routing.route_after_manager_review,
        {"dispatch": "dispatch", "review": "review", "fail": "fail"},
    )
    builder.add_conditional_edges(
        "review", routing.route_after_review, {"finish": "finish", "plan": "plan"}
    )
    builder.add_edge("finish", END)
    builder.add_edge("fail", END)

    return builder


def compile_graph(deps: GraphDeps, *, checkpointer=None) -> CompiledStateGraph:
    return build_graph(deps).compile(checkpointer=checkpointer)
