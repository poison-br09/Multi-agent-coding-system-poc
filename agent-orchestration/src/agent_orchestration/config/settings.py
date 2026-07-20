"""Typed application settings loaded from environment / .env.

Mirrors the configuration surface in the POC handoff doc (§16): LLM provider
selection, Langfuse Cloud, runtime paths, and graph limits. Nothing here
should be imported by graph/agent modules directly for values -- callers take
a `Settings` instance so tests can construct isolated configurations.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- LLM provider ---
    llm_provider: str = Field(default="fake", alias="LLM_PROVIDER")
    llm_model: str = Field(default="fake-model", alias="LLM_MODEL")
    llm_base_url: str | None = Field(default=None, alias="LLM_BASE_URL")
    llm_api_key: str | None = Field(default=None, alias="LLM_API_KEY")
    llm_timeout_seconds: float = Field(default=180.0, alias="LLM_TIMEOUT_SECONDS")

    # --- Langfuse Cloud ---
    langfuse_public_key: str | None = Field(default=None, alias="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: str | None = Field(default=None, alias="LANGFUSE_SECRET_KEY")
    langfuse_host: str | None = Field(default=None, alias="LANGFUSE_HOST")
    langfuse_enabled: bool = Field(default=False, alias="LANGFUSE_ENABLED")

    # --- Runtime paths ---
    requirements_dir: Path = Field(
        default=Path("../folder-with-requirements"), alias="REQUIREMENTS_DIR"
    )
    development_work_dir: Path = Field(
        default=Path("../development-work"), alias="DEVELOPMENT_WORK_DIR"
    )
    runs_dir: Path = Field(default=Path("runs"), alias="RUNS_DIR")
    logs_dir: Path = Field(default=Path("logs"), alias="LOGS_DIR")

    # --- Graph limits ---
    max_manager_iterations: int = Field(default=20, alias="MAX_MANAGER_ITERATIONS")
    max_task_retries: int = Field(default=2, alias="MAX_TASK_RETRIES")
    max_handoffs_per_task: int = Field(default=3, alias="MAX_HANDOFFS_PER_TASK")
    command_timeout_seconds: int = Field(default=120, alias="COMMAND_TIMEOUT_SECONDS")

    # --- Logging ---
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    service_name: str = Field(default="agent-orchestration", alias="SERVICE_NAME")
    environment: str = Field(default="development", alias="ENVIRONMENT")

    @field_validator("requirements_dir", "development_work_dir", "runs_dir", "logs_dir")
    @classmethod
    def _resolve_path(cls, value: Path) -> Path:
        return value.expanduser().resolve()

    @field_validator("llm_provider")
    @classmethod
    def _lower_provider(cls, value: str) -> str:
        return value.lower()


def load_settings(**overrides: object) -> Settings:
    """Build a Settings instance, allowing test-time overrides."""

    return Settings(**overrides)
