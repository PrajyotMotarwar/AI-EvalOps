from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class EvaluationModuleType(StrEnum):
    RAG = "rag"
    HALLUCINATION = "hallucination"
    JUDGE = "judge"
    PROMPT = "prompt"
    PIPELINE = "pipeline"


class EvaluationRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class MetricMeasurementType(StrEnum):
    MEASURED = "measured"
    ESTIMATED = "estimated"
    UNAVAILABLE = "unavailable"


class MetricResult(BaseModel):
    name: str
    value: float | None = None
    measurement_type: MetricMeasurementType = MetricMeasurementType.MEASURED
    unit: str | None = None
    explanation: str | None = None
    threshold: float | None = None
    passed: bool | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TokenUsageSummary(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    measurement_type: MetricMeasurementType = MetricMeasurementType.UNAVAILABLE
    cost_usd: float | None = None
    cost_measurement_type: MetricMeasurementType = MetricMeasurementType.UNAVAILABLE


class ModuleEvaluationOutput(BaseModel):
    module: EvaluationModuleType
    status: EvaluationRunStatus = EvaluationRunStatus.COMPLETED
    model_id: str | None = None
    dataset_version_id: str | None = None
    metrics: list[MetricResult] = Field(default_factory=list)
    overall_score: float | None = None
    token_usage: TokenUsageSummary = Field(default_factory=TokenUsageSummary)
    latency_ms: float | None = None
    artifacts: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def metric_map(self) -> dict[str, MetricResult]:
        return {m.name: m for m in self.metrics}
