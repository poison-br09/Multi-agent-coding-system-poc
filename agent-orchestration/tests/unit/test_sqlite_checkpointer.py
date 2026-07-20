from __future__ import annotations

from pathlib import Path
from typing import Annotated, TypedDict

import pytest
from langgraph.graph import END, START, StateGraph

from agent_orchestration.checkpoint.sqlite_saver import checkpoint_db_path, sqlite_checkpointer


class _CounterState(TypedDict):
    steps: Annotated[list[str], lambda a, b: a + b]


async def _step_one(state: _CounterState) -> dict:
    return {"steps": ["one"]}


async def _step_two(state: _CounterState) -> dict:
    return {"steps": ["two"]}


def _build_graph():
    builder = StateGraph(_CounterState)
    builder.add_node("step_one", _step_one)
    builder.add_node("step_two", _step_two)
    builder.add_edge(START, "step_one")
    builder.add_edge("step_one", "step_two")
    builder.add_edge("step_two", END)
    return builder


@pytest.mark.asyncio
async def test_checkpoint_db_is_created_under_runs_dir(tmp_workspace: dict[str, Path]) -> None:
    run_id = "run_ckpt_1"
    async with sqlite_checkpointer(tmp_workspace["runs_dir"], run_id) as saver:
        graph = _build_graph().compile(checkpointer=saver)
        config = {"configurable": {"thread_id": run_id}}
        await graph.ainvoke({"steps": []}, config=config)

    db_path = checkpoint_db_path(tmp_workspace["runs_dir"], run_id)
    assert db_path.is_file()


@pytest.mark.asyncio
async def test_state_resumes_from_a_fresh_saver_pointed_at_the_same_db(
    tmp_workspace: dict[str, Path],
) -> None:
    run_id = "run_ckpt_2"
    config = {"configurable": {"thread_id": run_id}}

    async with sqlite_checkpointer(tmp_workspace["runs_dir"], run_id) as saver:
        graph = _build_graph().compile(checkpointer=saver)
        result = await graph.ainvoke({"steps": []}, config=config)
        assert result["steps"] == ["one", "two"]

    # A brand new saver/process pointed at the same sqlite file must see the
    # same persisted checkpoint -- this is what "resume runs... locally" means.
    async with sqlite_checkpointer(tmp_workspace["runs_dir"], run_id) as resumed_saver:
        graph = _build_graph().compile(checkpointer=resumed_saver)
        state = await graph.aget_state(config)
        assert state.values["steps"] == ["one", "two"]
