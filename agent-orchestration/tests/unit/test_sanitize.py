from __future__ import annotations

from agent_orchestration.observability.sanitize import REDACTED, sanitize_text, sanitize_value


def test_redacts_known_secret_keys() -> None:
    data = {"llm_api_key": "sk-real-secret", "note": "fine"}
    sanitized = sanitize_value(data)
    assert sanitized["llm_api_key"] == REDACTED
    assert sanitized["note"] == "fine"


def test_redacts_nested_secret_keys() -> None:
    data = {"config": {"password": "hunter2", "host": "example.com"}}
    sanitized = sanitize_value(data)
    assert sanitized["config"]["password"] == REDACTED
    assert sanitized["config"]["host"] == "example.com"


def test_redacts_secret_keys_in_lists_of_dicts() -> None:
    data = [{"token": "abc123"}, {"other": "value"}]
    sanitized = sanitize_value(data)
    assert sanitized[0]["token"] == REDACTED
    assert sanitized[1]["other"] == "value"


def test_redacts_bearer_tokens_in_free_text() -> None:
    text = "calling with header Authorization: Bearer sk-abc123.def456"
    sanitized = sanitize_text(text)
    assert "sk-abc123" not in sanitized
    assert REDACTED in sanitized


def test_non_secret_values_pass_through_unchanged() -> None:
    assert sanitize_value(42) == 42
    assert sanitize_value(None) is None
    assert sanitize_value(True) is True
