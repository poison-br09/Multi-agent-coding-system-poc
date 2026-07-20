"""`AcceptanceCriteria` lives in its own module (rather than `plan.py`) purely
to avoid a `plan.py` <-> `agent_io.py` import cycle: `TaskRecord` (in
`plan.py`) needs to reference `AgentOutput` (in `agent_io.py`), and
`AgentInput`/`WorkItem` both need `AcceptanceCriteria`.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class AcceptanceCriteria(BaseModel):
    description: str
    criteria: list[str] = Field(default_factory=list)
