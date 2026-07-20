"""The initial capability catalog (handoff doc §9, §21 capability table).

Plans and handoff requests reference these strings, never an agent's class
or filename. Adding a capability means registering a new factory in
`capabilities/registry.py` bootstrap -- it never requires touching the graph.
"""

from __future__ import annotations

REQUIREMENTS_ANALYSIS = "requirements_analysis"
DATABASE_ENGINEERING = "database_engineering"
BACKEND_ENGINEERING = "backend_engineering"
FRONTEND_ENGINEERING = "frontend_engineering"
TEST_ENGINEERING = "test_engineering"
CODE_REVIEW = "code_review"
DOCUMENTATION = "documentation"

ALL_CAPABILITIES = (
    REQUIREMENTS_ANALYSIS,
    DATABASE_ENGINEERING,
    BACKEND_ENGINEERING,
    FRONTEND_ENGINEERING,
    TEST_ENGINEERING,
    CODE_REVIEW,
    DOCUMENTATION,
)
