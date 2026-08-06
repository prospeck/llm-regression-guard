from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Category = Literal["billing", "technical", "account", "general"]
Difficulty = Literal["easy", "medium", "hard", "adversarial"]
RunStatus = Literal["pass", "warning", "critical"]


class PromptExample(BaseModel):
    input: str
    output: dict[str, str]


class PromptConfig(BaseModel):
    version: str
    created_at: datetime
    description: str
    system_prompt: str
    examples: list[PromptExample] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    source_path: Path | None = None


class ClassificationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Category
    summary: str = Field(min_length=3, max_length=280)

    @field_validator("summary")
    @classmethod
    def normalize_summary(cls, value: str) -> str:
        return " ".join(value.split())


class UsageMetrics(BaseModel):
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class ProviderResponse(BaseModel):
    output: ClassificationOutput
    usage: UsageMetrics = Field(default_factory=UsageMetrics)
    raw_output: str = ""


class GoldenCase(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]+$")
    input: str = Field(min_length=1)
    expected: ClassificationOutput
    expected_difficulty: Difficulty
    notes: str
    tags: list[str] = Field(default_factory=list)


class GoldenDataset(BaseModel):
    dataset_version: str
    created_at: datetime
    description: str
    review_status: Literal["needs_human_review", "human_verified"]
    cases: list[GoldenCase]

    @field_validator("cases")
    @classmethod
    def stable_ids_are_unique(cls, value: list[GoldenCase]) -> list[GoldenCase]:
        ids = [case.id for case in value]
        if len(ids) != len(set(ids)):
            raise ValueError("Golden case IDs must be unique")
        return value


class CaseResult(BaseModel):
    case_id: str
    category: Category
    difficulty: Difficulty
    email: str
    expected: ClassificationOutput
    actual: ClassificationOutput | None = None
    category_match: bool = False
    summary_score: float = Field(default=0, ge=0, le=5)
    passed: bool = False
    latency_ms: float = Field(ge=0)
    usage: UsageMetrics = Field(default_factory=UsageMetrics)
    raw_output: str = ""
    error: str | None = None


class RunSummary(BaseModel):
    run_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    prompt_version: str
    prompt_path: str
    dataset_version: str
    provider: str
    model: str
    total_cases: int
    passed_cases: int
    pass_rate: float = Field(ge=0, le=1)
    category_accuracy: dict[Category, float]
    mean_summary_score: float = Field(ge=0, le=5)
    mean_latency_ms: float = Field(ge=0)
    total_input_tokens: int = Field(ge=0)
    total_output_tokens: int = Field(ge=0)
    results: list[CaseResult]


class CaseFlip(BaseModel):
    case_id: str
    category: Category
    old_output: ClassificationOutput | None
    new_output: ClassificationOutput | None
    old_summary_score: float
    new_summary_score: float


class ComparisonReport(BaseModel):
    baseline_run_id: str | None
    candidate_run_id: str
    status: RunStatus
    pass_rate_delta: float
    baseline_pass_rate: float | None
    candidate_pass_rate: float
    per_category_delta: dict[Category, float]
    regressions: list[CaseFlip]
    improvements: list[CaseFlip]
    slow_drift_detected: bool = False
    rolling_average: float | None = None
    warning_threshold: float
    critical_threshold: float


class AlertResult(BaseModel):
    sent: bool
    reason: str
