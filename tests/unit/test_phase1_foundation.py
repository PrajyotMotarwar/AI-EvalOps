from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.logging import redact_secrets
from app.main import app
from evaluation_engine import (
    GateCondition,
    GateOutcome,
    MetricMeasurementType,
    MetricResult,
    evaluate_quality_gate,
)


def test_health_endpoint() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_secret_redaction() -> None:
    msg = "Authorization: Bearer sk-1234567890abcdef and api_key=mysecretvalue"
    redacted = redact_secrets(msg)
    assert "sk-1234567890abcdef" not in redacted
    assert "mysecretvalue" not in redacted
    assert "***REDACTED***" in redacted


def test_quality_gate_missing_metric_never_passes() -> None:
    conditions = [
        GateCondition(metric_name="faithfulness", operator=">=", threshold=0.8, required=True)
    ]
    res = evaluate_quality_gate(conditions, {})
    assert res.overall_outcome == GateOutcome.INSUFFICIENT_DATA


def test_quality_gate_pass_and_fail() -> None:
    conditions = [
        GateCondition(metric_name="faithfulness", operator=">=", threshold=0.8),
        GateCondition(metric_name="hallucination_rate", operator="<=", threshold=0.1),
    ]
    metrics_pass = {
        "faithfulness": MetricResult(
            name="faithfulness", value=0.9, measurement_type=MetricMeasurementType.MEASURED
        ),
        "hallucination_rate": MetricResult(
            name="hallucination_rate", value=0.05, measurement_type=MetricMeasurementType.MEASURED
        ),
    }
    assert evaluate_quality_gate(conditions, metrics_pass).overall_outcome == GateOutcome.PASS

    metrics_fail = {
        "faithfulness": MetricResult(
            name="faithfulness", value=0.6, measurement_type=MetricMeasurementType.MEASURED
        ),
        "hallucination_rate": MetricResult(
            name="hallucination_rate", value=0.05, measurement_type=MetricMeasurementType.MEASURED
        ),
    }
    assert evaluate_quality_gate(conditions, metrics_fail).overall_outcome == GateOutcome.FAIL
