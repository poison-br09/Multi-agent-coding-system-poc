"""Entrypoint (handoff doc §17 step 10, §19): `agent-orchestration` (or
`python -m agent_orchestration.app`) starts one new orchestration run against
`REQUIREMENTS_DIR`, writing generated files under `DEVELOPMENT_WORK_DIR` and
a completion/failure report artifact under `runs/<run_id>/artifacts/`.

Swapping `LLM_PROVIDER=fake` for `LLM_PROVIDER=nemotron` (plus the Nemotron
env vars in `.env`) is the only change needed to run against a real model --
nothing here, in the graph, or in the agents changes.
"""

from __future__ import annotations

import asyncio
import logging

from agent_orchestration.artifacts.manifest_store import ArtifactStore
from agent_orchestration.capabilities.bootstrap import build_default_registry
from agent_orchestration.checkpoint.sqlite_saver import sqlite_checkpointer
from agent_orchestration.config.settings import load_settings
from agent_orchestration.contracts.state import WorkflowState, new_workflow_state
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.limits import GraphLimits
from agent_orchestration.graph.state_graph import compile_graph
from agent_orchestration.llm.factory import build_provider
from agent_orchestration.observability.langfuse_client import Telemetry
from agent_orchestration.observability.logging_setup import configure_logging
from agent_orchestration.runtime_ids import new_run_id

logger = logging.getLogger(__name__)


async def run() -> WorkflowState:
    settings = load_settings()
    configure_logging(
        service=settings.service_name,
        environment=settings.environment,
        log_level=settings.log_level,
        logs_dir=settings.logs_dir,
    )

    run_id = new_run_id()
    provider = build_provider(settings)
    telemetry = Telemetry.from_settings(settings)
    artifact_store = ArtifactStore(settings.runs_dir / run_id / "artifacts")
    registry = build_default_registry(provider=provider, telemetry=telemetry, artifact_store=artifact_store)
    deps = GraphDeps(
        settings=settings,
        provider=provider,
        registry=registry,
        artifact_store=artifact_store,
        telemetry=telemetry,
        limits=GraphLimits.from_settings(settings),
    )

    settings.development_work_dir.mkdir(parents=True, exist_ok=True)

    logger.info(
        "starting orchestration run",
        extra={"event": "run_started", "status": "running", "run_id": run_id},
    )

    async with sqlite_checkpointer(settings.runs_dir, run_id) as checkpointer:
        graph = compile_graph(deps, checkpointer=checkpointer)
        config = {"configurable": {"thread_id": run_id}, "recursion_limit": 100}
        with telemetry.observation(name="run", as_type="span", metadata={"run_id": run_id}) as span:
            final_state = await graph.ainvoke(new_workflow_state(run_id=run_id), config=config)
            span.update(output={"status": str(final_state["status"])})

    telemetry.flush()
    logger.info(
        "orchestration run finished",
        extra={"event": "run_finished", "status": str(final_state["status"]), "run_id": run_id},
    )
    return final_state


def main() -> None:
    final_state = asyncio.run(run())
    print(f"Run {final_state['run_id']} finished with status: {final_state['status']}")


if __name__ == "__main__":
    main()
