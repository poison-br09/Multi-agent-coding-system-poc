"""Loads prompt text from `agent-orchestration/prompts/` (handoff doc §4
root structure) instead of embedding it as inline Python strings, so
editing a prompt never requires touching node/agent code.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    """Load `prompts/<name>.md`, stripped of trailing whitespace.

    `name` may include subdirectories, e.g. `"capabilities/backend_engineering"`.
    """

    path = PROMPTS_DIR / f"{name}.md"
    return path.read_text(encoding="utf-8").strip()
