from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MRG_", extra="ignore")

    database_path: Path = Path("runtime/model-regression.db")
    report_dir: Path = Path("reports")
    dataset_path: Path = Path("data/golden_dataset_v1.json")
    prompt_path: Path = Path("prompts/v1.yaml")

    provider: Literal["rules", "ollama", "openai"] = "rules"
    model: str = "deterministic-rules-v1"
    judge: Literal["lexical", "ollama", "openai"] = "lexical"
    judge_model: str = "llama3.2:3b"
    ollama_base_url: str = "http://localhost:11434"
    openai_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("MRG_OPENAI_API_KEY", "OPENAI_API_KEY"),
    )

    concurrency: int = Field(default=8, ge=1, le=50)
    request_timeout_seconds: float = Field(default=90, ge=5, le=300)
    summary_pass_score: float = Field(default=2.0, ge=1, le=5)
    warning_threshold: float = Field(default=0.03, ge=0, le=1)
    critical_threshold: float = Field(default=0.08, ge=0, le=1)
    drift_window: int = Field(default=7, ge=3, le=30)
    drift_minimum_pass_rate: float = Field(default=0.85, ge=0, le=1)

    slack_webhook_url: str | None = None
    report_base_url: str | None = None

    @model_validator(mode="after")
    def validate_thresholds(self) -> Settings:
        if self.warning_threshold >= self.critical_threshold:
            raise ValueError("warning_threshold must be lower than critical_threshold")
        if self.provider == "openai" and not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required only when MRG_PROVIDER=openai")
        return self

    def ensure_directories(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.report_dir.mkdir(parents=True, exist_ok=True)
