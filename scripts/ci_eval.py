"""CI/CD CLI for running prompt tests and enforcing quality gates."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

from evaluation_engine import GateCondition, GateOutcome, evaluate_quality_gate
from model_gateway import ModelProvider
from prompt_testing import (
    AssertionSpec,
    PromptTestCaseInput,
    PromptTestingInput,
    PromptTestRunner,
)


async def _run(args: argparse.Namespace) -> int:
    with open(args.suite, encoding="utf-8") as f:
        suite = json.load(f)

    runner = PromptTestRunner()
    out = await runner.evaluate(
        PromptTestingInput(
            template_text=suite["template_text"],
            system_prompt=suite.get("system_prompt"),
            provider=ModelProvider(args.provider),
            model_identifier=args.model,
            test_cases=[
                PromptTestCaseInput(
                    name=tc["name"],
                    variables=tc.get("variables", {}),
                    assertions=[AssertionSpec(**a) for a in tc.get("assertions", [])],
                )
                for tc in suite["test_cases"]
            ],
            baseline_pass_rate=suite.get("baseline_pass_rate"),
        )
    )

    gate = evaluate_quality_gate(
        [GateCondition(metric_name="pass_rate", operator=">=", threshold=args.min_pass_rate)],
        out.metric_map(),
    )
    summary = {
        "pass_rate": out.overall_score,
        "gate_outcome": gate.overall_outcome.value,
        "regression": out.artifacts["regression"],
    }
    print(json.dumps(summary, indent=2))
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump({"summary": summary, "details": out.model_dump()}, f, indent=2, default=str)

    if gate.overall_outcome != GateOutcome.PASS or out.artifacts["regression"]["regression_detected"]:
        return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="AI EvalOps CI/CD Evaluation Runner")
    parser.add_argument("--suite", required=True, help="Path to JSON prompt test suite")
    parser.add_argument("--provider", default="deterministic_test")
    parser.add_argument("--model", default="det-v1")
    parser.add_argument("--min-pass-rate", type=float, default=0.8)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    sys.exit(asyncio.run(_run(args)))


if __name__ == "__main__":
    main()
