from __future__ import annotations

import json
import re
import time
from typing import Any, Literal

import jsonschema
from jinja2 import StrictUndefined, meta
from jinja2.sandbox import SandboxedEnvironment
from pydantic import BaseModel, Field

from evaluation_engine.interfaces import BaseEvaluator
from evaluation_engine.schemas import (
    EvaluationModuleType,
    MetricMeasurementType,
    MetricResult,
    ModuleEvaluationOutput,
)
from model_gateway import GatewayRequest, ModelProvider, UnifiedModelGateway

_SANDBOX_ENV = SandboxedEnvironment(undefined=StrictUndefined, autoescape=False)


def extract_template_variables(template_text: str) -> list[str]:
    ast = _SANDBOX_ENV.parse(template_text)
    return sorted(meta.find_undeclared_variables(ast))


def render_prompt_safe(template_text: str, variables: dict[str, Any]) -> str:
    tmpl = _SANDBOX_ENV.from_string(template_text)
    return tmpl.render(**variables)


class AssertionSpec(BaseModel):
    type: Literal[
        "exact_match",
        "contains_all",
        "not_contains",
        "regex",
        "json_schema",
        "min_length",
        "max_length",
        "latency_lt_ms",
        "cost_lt_usd",
    ]
    value: Any
    description: str | None = None


class AssertionResult(BaseModel):
    type: str
    passed: bool
    reason: str


def evaluate_assertion(
    spec: AssertionSpec,
    output: str,
    latency_ms: float | None = None,
    cost_usd: float | None = None,
) -> AssertionResult:
    t = spec.type
    val = spec.value

    if t == "exact_match":
        ok = output.strip() == str(val).strip()
        return AssertionResult(type=t, passed=ok, reason="Exact match." if ok else "Output did not match expected.")

    if t == "contains_all":
        keywords = [str(k) for k in (val if isinstance(val, list) else [val])]
        missing = [k for k in keywords if k.lower() not in output.lower()]
        ok = len(missing) == 0
        return AssertionResult(type=t, passed=ok, reason="All keywords present." if ok else f"Missing keywords: {missing}")

    if t == "not_contains":
        forbidden = [str(k) for k in (val if isinstance(val, list) else [val])]
        found = [k for k in forbidden if k.lower() in output.lower()]
        ok = len(found) == 0
        return AssertionResult(type=t, passed=ok, reason="No forbidden keywords." if ok else f"Found forbidden: {found}")

    if t == "regex":
        ok = bool(re.search(str(val), output))
        return AssertionResult(type=t, passed=ok, reason="Regex matched." if ok else f"Regex '{val}' did not match.")

    if t == "json_schema":
        try:
            parsed = json.loads(output)
            jsonschema.validate(instance=parsed, schema=val)
            return AssertionResult(type=t, passed=True, reason="Valid JSON matching schema.")
        except Exception as exc:  # noqa: BLE001
            return AssertionResult(type=t, passed=False, reason=f"JSON schema validation failed: {exc}")

    if t == "min_length":
        ok = len(output) >= int(val)
        return AssertionResult(type=t, passed=ok, reason=f"Length {len(output)} >= {val}." if ok else f"Length {len(output)} < {val}.")

    if t == "max_length":
        ok = len(output) <= int(val)
        return AssertionResult(type=t, passed=ok, reason=f"Length {len(output)} <= {val}." if ok else f"Length {len(output)} > {val}.")

    if t == "latency_lt_ms":
        if latency_ms is None:
            return AssertionResult(type=t, passed=False, reason="Latency unavailable.")
        ok = latency_ms < float(val)
        return AssertionResult(type=t, passed=ok, reason=f"Latency {latency_ms}ms < {val}ms.")

    if t == "cost_lt_usd":
        if cost_usd is None:
            return AssertionResult(type=t, passed=False, reason="Cost unavailable.")
        ok = cost_usd < float(val)
        return AssertionResult(type=t, passed=ok, reason=f"Cost ${cost_usd} < ${val}.")

    return AssertionResult(type=t, passed=False, reason=f"Unsupported assertion type: {t}")


class PromptTestCaseInput(BaseModel):
    name: str
    variables: dict[str, Any] = Field(default_factory=dict)
    assertions: list[AssertionSpec] = Field(default_factory=list)


class PromptTestingInput(BaseModel):
    template_text: str
    system_prompt: str | None = None
    provider: ModelProvider = ModelProvider.DETERMINISTIC_TEST
    model_identifier: str = "det-v1"
    api_key: str | None = None
    base_url: str | None = None
    test_cases: list[PromptTestCaseInput] = Field(default_factory=list)
    baseline_pass_rate: float | None = None
    baseline_avg_latency_ms: float | None = None
    regression_tolerance: float = 0.05


class RegressionReport(BaseModel):
    regression_detected: bool
    pass_rate_delta: float | None = None
    latency_delta_ms: float | None = None
    reasons: list[str] = Field(default_factory=list)


def detect_regression(
    current_pass_rate: float,
    baseline_pass_rate: float | None,
    current_latency_ms: float | None = None,
    baseline_latency_ms: float | None = None,
    tolerance: float = 0.05,
) -> RegressionReport:
    if baseline_pass_rate is None:
        return RegressionReport(regression_detected=False)

    reasons: list[str] = []
    delta = round(current_pass_rate - baseline_pass_rate, 4)
    if delta < -tolerance:
        reasons.append(
            f"Pass rate dropped by {abs(delta):.2%} (from {baseline_pass_rate:.2%} to {current_pass_rate:.2%})."
        )

    lat_delta: float | None = None
    if current_latency_ms is not None and baseline_latency_ms is not None and baseline_latency_ms > 0:
        lat_delta = round(current_latency_ms - baseline_latency_ms, 2)
        if current_latency_ms > baseline_latency_ms * 1.5 and lat_delta > 250.0:
            reasons.append(f"Latency increased by {lat_delta}ms (>50% over baseline).")

    return RegressionReport(
        regression_detected=len(reasons) > 0,
        pass_rate_delta=delta,
        latency_delta_ms=lat_delta,
        reasons=reasons,
    )


class PromptTestRunner(BaseEvaluator[PromptTestingInput, dict[str, Any]]):
    module_name = "prompt_testing"

    def __init__(self, gateway: UnifiedModelGateway | None = None) -> None:
        self.gateway = gateway or UnifiedModelGateway()

    async def evaluate(
        self, payload: PromptTestingInput, config: dict[str, Any] | None = None, **kwargs: Any
    ) -> ModuleEvaluationOutput:
        start = time.perf_counter()
        case_results: list[dict[str, Any]] = []
        passed_cases = 0
        latencies: list[float] = []

        for tc in payload.test_cases:
            rendered = render_prompt_safe(payload.template_text, tc.variables)
            messages: list[dict[str, str]] = []
            if payload.system_prompt:
                messages.append({"role": "system", "content": payload.system_prompt})
            messages.append({"role": "user", "content": rendered})

            gw_resp = await self.gateway.generate(
                GatewayRequest(
                    provider=payload.provider,
                    model_identifier=payload.model_identifier,
                    messages=messages,
                    api_key=payload.api_key,
                    base_url=payload.base_url,
                )
            )
            latencies.append(gw_resp.latency_ms)

            assertion_results = [
                evaluate_assertion(a, gw_resp.content, gw_resp.latency_ms, gw_resp.cost_usd)
                for a in tc.assertions
            ]
            case_passed = all(ar.passed for ar in assertion_results)
            if case_passed:
                passed_cases += 1

            case_results.append(
                {
                    "name": tc.name,
                    "rendered_prompt": rendered,
                    "output": gw_resp.content,
                    "latency_ms": gw_resp.latency_ms,
                    "passed": case_passed,
                    "assertions": [ar.model_dump() for ar in assertion_results],
                }
            )

        total = len(payload.test_cases)
        pass_rate = round(passed_cases / total, 4) if total > 0 else 0.0
        avg_lat = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
        regression = detect_regression(
            pass_rate,
            payload.baseline_pass_rate,
            avg_lat,
            payload.baseline_avg_latency_ms,
            payload.regression_tolerance,
        )

        metrics = [
            MetricResult(
                name="pass_rate",
                value=pass_rate,
                measurement_type=MetricMeasurementType.MEASURED,
                explanation=f"{passed_cases}/{total} test cases passed.",
            ),
            MetricResult(
                name="avg_latency_ms",
                value=avg_lat,
                measurement_type=MetricMeasurementType.MEASURED,
            ),
        ]
        total_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return ModuleEvaluationOutput(
            module=EvaluationModuleType.PROMPT,
            model_id=payload.model_identifier,
            metrics=metrics,
            overall_score=pass_rate,
            latency_ms=total_ms,
            artifacts={
                "case_results": case_results,
                "regression": regression.model_dump(),
            },
        )
