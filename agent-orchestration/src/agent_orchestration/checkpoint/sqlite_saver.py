"""SQLite-backed LangGraph checkpointer (handoff doc §17 step 6, tech stack
table: "SQLite checkpointer for POC ... interface should permit later
PostgreSQL persistence").

One checkpoint database per run, under `runs/<run_id>/checkpoints.sqlite`.
Depends only on the LangGraph checkpointer interface -- never on
`graph/*` -- so swapping to Postgres later is a single function here, not a
graph change.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver


@asynccontextmanager
async def sqlite_checkpointer(runs_dir: Path, run_id: str) -> AsyncIterator[AsyncSqliteSaver]:
    db_path = runs_dir / run_id / "checkpoints.sqlite"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(db_path)) as saver:
        yield saver


def checkpoint_db_path(runs_dir: Path, run_id: str) -> Path:
    return runs_dir / run_id / "checkpoints.sqlite"
