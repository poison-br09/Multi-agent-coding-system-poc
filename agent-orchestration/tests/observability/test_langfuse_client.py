from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agent_orchestration.config.settings import Settings
from agent_orchestration.observability.langfuse_client import Telemetry, _NullObservation


class _FakeSpanContextManager:
    def __init__(self, span: Any, *, raise_on_enter: bool = False, raise_on_exit: bool = False) -> None:
        self._span = span
        self._raise_on_enter = raise_on_enter
        self._raise_on_exit = raise_on_exit
        self.exit_args: tuple[Any, Any, Any] | None = None

    def __enter__(self) -> Any:
        if self._raise_on_enter:
            raise RuntimeError("boom on enter")
        return self._span

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        self.exit_args = (exc_type, exc, tb)
        if self._raise_on_exit:
            raise RuntimeError("boom on exit")
        return False


class _FakeClient:
    def __init__(self, cm: _FakeSpanContextManager, *, flush_raises: bool = False) -> None:
        self._cm = cm
        self._flush_raises = flush_raises
        self.calls: list[dict[str, Any]] = []
        self.flush_called = False

    def start_as_current_observation(self, **kwargs: Any) -> _FakeSpanContextManager:
        self.calls.append(kwargs)
        return self._cm

    def flush(self) -> None:
        self.flush_called = True
        if self._flush_raises:
            raise RuntimeError("flush failed")


def _settings(tmp_workspace: dict[str, Path], **overrides: object) -> Settings:
    return Settings(
        REQUIREMENTS_DIR=tmp_workspace["requirements_dir"],
        DEVELOPMENT_WORK_DIR=tmp_workspace["development_work_dir"],
        _env_file=None,
        **overrides,
    )


def test_disabled_telemetry_yields_null_observation() -> None:
    telemetry = Telemetry(enabled=False)
    with telemetry.observation(name="dispatch") as span:
        assert isinstance(span, _NullObservation)
        span.update(output="fine")  # no-op, must not raise


def test_from_settings_disabled_when_langfuse_disabled(tmp_workspace: dict[str, Path]) -> None:
    settings = _settings(tmp_workspace, LANGFUSE_ENABLED=False)
    telemetry = Telemetry.from_settings(settings)
    assert telemetry.enabled is False


def test_from_settings_gracefully_degrades_on_construction_failure(
    tmp_workspace: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    import langfuse

    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("no network in tests")

    monkeypatch.setattr(langfuse, "Langfuse", _boom)
    settings = _settings(
        tmp_workspace,
        LANGFUSE_ENABLED=True,
        LANGFUSE_PUBLIC_KEY="pk",
        LANGFUSE_SECRET_KEY="sk",
        LANGFUSE_HOST="https://cloud.langfuse.com",
    )
    telemetry = Telemetry.from_settings(settings)
    assert telemetry.enabled is False


def test_observation_success_path_sanitizes_metadata_and_yields_span() -> None:
    cm = _FakeSpanContextManager(span=object())
    client = _FakeClient(cm)
    telemetry = Telemetry(enabled=True, client=client)

    with telemetry.observation(name="execute_agent", as_type="agent", metadata={"api_key": "secret"}) as span:
        assert span is cm._span

    assert client.calls[0]["metadata"]["api_key"] == "***REDACTED***"
    assert cm.exit_args == (None, None, None)


def test_observation_reraises_caller_exception_through_span_exit() -> None:
    cm = _FakeSpanContextManager(span=object())
    client = _FakeClient(cm)
    telemetry = Telemetry(enabled=True, client=client)

    with pytest.raises(ValueError, match="node blew up"):
        with telemetry.observation(name="execute_agent") as span:
            raise ValueError("node blew up")

    assert cm.exit_args is not None
    assert cm.exit_args[0] is ValueError


def test_observation_start_failure_degrades_to_null_observation() -> None:
    cm = _FakeSpanContextManager(span=object(), raise_on_enter=True)
    client = _FakeClient(cm)
    telemetry = Telemetry(enabled=True, client=client)

    with telemetry.observation(name="execute_agent") as span:
        assert isinstance(span, _NullObservation)


def test_observation_exit_failure_does_not_mask_success() -> None:
    cm = _FakeSpanContextManager(span=object(), raise_on_exit=True)
    client = _FakeClient(cm)
    telemetry = Telemetry(enabled=True, client=client)

    with telemetry.observation(name="execute_agent") as span:
        assert span is cm._span
    # no exception propagated even though the real span's __exit__ failed


def test_observation_exit_failure_still_reraises_original_caller_exception() -> None:
    cm = _FakeSpanContextManager(span=object(), raise_on_exit=True)
    client = _FakeClient(cm)
    telemetry = Telemetry(enabled=True, client=client)

    with pytest.raises(ValueError, match="original failure"):
        with telemetry.observation(name="execute_agent"):
            raise ValueError("original failure")


def test_flush_is_noop_when_disabled() -> None:
    Telemetry(enabled=False).flush()  # must not raise


def test_flush_swallows_client_errors() -> None:
    cm = _FakeSpanContextManager(span=object())
    client = _FakeClient(cm, flush_raises=True)
    telemetry = Telemetry(enabled=True, client=client)
    telemetry.flush()  # must not raise
    assert client.flush_called is True
