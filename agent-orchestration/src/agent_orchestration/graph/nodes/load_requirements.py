"""`load_requirements` (handoff doc §7): read allowed Markdown inputs,
calculate hashes, build normalized `RequirementFile` records.

Task-agnostic by construction (§1): this reads whatever `*.md` files exist in
`settings.requirements_dir` -- nothing here references a filename, ticket
prefix, or workload-specific pattern.
"""

from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable

from agent_orchestration.contracts.enums import RunStatus
from agent_orchestration.contracts.state import ErrorRecord, RequirementFile, WorkflowState
from agent_orchestration.errors import ErrorCategory
from agent_orchestration.graph.deps import GraphDeps
from agent_orchestration.graph.nodes._util import now_iso
from agent_orchestration.runtime_ids import new_error_id

NodeFn = Callable[[WorkflowState], Awaitable[dict]]


def build(deps: GraphDeps) -> NodeFn:
    async def load_requirements(state: WorkflowState) -> dict:
        requirements_dir = deps.settings.requirements_dir

        if not requirements_dir.is_dir():
            return {
                "status": RunStatus.FAILED,
                "errors": [
                    ErrorRecord(
                        error_id=new_error_id(),
                        category=ErrorCategory.CONFIGURATION,
                        node="load_requirements",
                        message=f"requirements directory not found: {requirements_dir}",
                        created_at=now_iso(),
                    )
                ],
            }

        paths = sorted(requirements_dir.glob("*.md"))
        if not paths:
            return {
                "status": RunStatus.FAILED,
                "errors": [
                    ErrorRecord(
                        error_id=new_error_id(),
                        category=ErrorCategory.VALIDATION,
                        node="load_requirements",
                        message=f"no requirement (*.md) files found in {requirements_dir}",
                        created_at=now_iso(),
                    )
                ],
            }

        requirement_files = []
        for path in paths:
            text = path.read_text(encoding="utf-8")
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            requirement_files.append(
                RequirementFile(file_id=path.stem, path=str(path), content_hash=digest, raw_text=text)
            )

        return {"requirement_files": requirement_files, "status": RunStatus.RUNNING}

    return load_requirements
