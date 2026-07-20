"""Redaction layer (handoff doc §14, §15): "Do not send secrets, raw API
keys, passwords, tokens, or unrestricted environment values to Langfuse" /
"Never log secrets or full authentication tokens."

Applied to every payload before it reaches a log record or a Langfuse span --
by key name (case-insensitive substring match against common secret-bearing
field names) and by value shape (bearer tokens embedded in free text).
"""

from __future__ import annotations

import re
from typing import Any

REDACTED = "***REDACTED***"

_SECRET_KEY_PATTERN = re.compile(
    r"(api[_-]?key|secret|token|password|passwd|authorization|credential)",
    re.IGNORECASE,
)
_BEARER_PATTERN = re.compile(r"Bearer\s+[A-Za-z0-9\-_.=]+", re.IGNORECASE)


def sanitize_text(text: str) -> str:
    return _BEARER_PATTERN.sub(f"Bearer {REDACTED}", text)


def sanitize_value(value: Any) -> Any:
    """Recursively redact secret-shaped keys/values in dicts, lists, and strings.

    Non-container, non-string values (ints, bools, None, ...) pass through
    unchanged.
    """

    if isinstance(value, dict):
        return {
            key: (REDACTED if _SECRET_KEY_PATTERN.search(str(key)) else sanitize_value(val))
            for key, val in value.items()
        }
    if isinstance(value, list):
        return [sanitize_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(sanitize_value(item) for item in value)
    if isinstance(value, str):
        return sanitize_text(value)
    return value
