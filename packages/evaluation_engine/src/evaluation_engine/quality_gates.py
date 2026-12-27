from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from evaluation_engine.schemas import MetricMeasurementType, MetricResult


class GateOutcome(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    INSUFFICIENT_DATA = "insufficient_data"


class GateCondition(BaseModel):
    metric_name: str
    operator: Literal[">=", "<=", ">", "<", "=="]
    threshold: float
    required: bool = True


class GateConditionResult(BaseModel):
    metric_name: str
    operator: str
    threshold: float
    actual_value: float | None
    measurement_type: str
    outcome: GateOutcome
    reason: str


class GateEvaluationResult(BaseModel):
    overall_outcome: GateOutcome
    conditions: list[GateConditionResult] = Field(default_factory=list)


def _compare(actual: float, operator: str, threshold: float) -> bool:
    if operator == ">=":
        return actual >= threshold
    if operator == "<=":
        return actual <= threshold
    if operator == ">":
        return actual > threshold
    if operator == "<":
        return actual < threshold
    if operator == "==":
        return actual == threshold
    raise ValueError(f"Unsupported operator: {operator}")


def evaluate_quality_gate(
    conditions: list[GateCondition],
    metrics: dict[str, MetricResult] | dict[str, float | None],
) -> GateEvaluationResult:
    """Evaluate quality gate conditions.

    Missing or unavailable required metrics NEVER silently pass: they return
    INSUFFICIENT_DATA, which makes the overall gate outcome INSUFFICIENT_DATA
    (unless another condition explicitly failed, in which case FAIL takes precedence).
    """
    results: list[GateConditionResult] = []
    has_fail = False
    has_insufficient = False

    for cond in conditions:
        raw = metrics.get(cond.metric_name)
        if raw is None:
            actual_val = None
            m_type = MetricMeasurementType.UNAVAILABLE.value
        elif isinstance(raw, MetricResult):
            actual_val = raw.value
            m_type = raw.measurement_type.value
        else:
            actual_val = float(raw)
            m_type = MetricMeasurementType.MEASURED.value

        if actual_val is None or m_type == MetricMeasurementType.UNAVAILABLE.value:
            outcome = GateOutcome.INSUFFICIENT_DATA if cond.required else GateOutcome.PASS
            if outcome == GateOutcome.INSUFFICIENT_DATA:
                has_insufficient = True
            results.append(
                GateConditionResult(
                    metric_name=cond.metric_name,
                    operator=cond.operator,
                    threshold=cond.threshold,
                    actual_value=None,
                    measurement_type=m_type,
                    outcome=outcome,
                    reason=(
                        "Required metric is missing or unavailable."
                        if cond.required
                        else "Optional metric unavailable; skipped."
                    ),
                )
            )
            continue

        passed = _compare(actual_val, cond.operator, cond.threshold)
        outcome = GateOutcome.PASS if passed else GateOutcome.FAIL
        if not passed:
            has_fail = True
        results.append(
            GateConditionResult(
                metric_name=cond.metric_name,
                operator=cond.operator,
                threshold=cond.threshold,
                actual_value=actual_val,
                measurement_type=m_type,
                outcome=outcome,
                reason=(
                    f"{actual_val:.4f} {cond.operator} {cond.threshold:.4f} satisfied."
                    if passed
                    else f"{actual_val:.4f} {cond.operator} {cond.threshold:.4f} failed."
                ),
            )
        )

    if has_fail:
        overall = GateOutcome.FAIL
    elif has_insufficient:
        overall = GateOutcome.INSUFFICIENT_DATA
    else:
        overall = GateOutcome.PASS

    return GateEvaluationResult(overall_outcome=overall, conditions=results)
