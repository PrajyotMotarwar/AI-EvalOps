from __future__ import annotations

import re
import time
from typing import Any

from pydantic import BaseModel, Field

from evaluation_engine.interfaces import BaseEvaluator
from evaluation_engine.schemas import (
    EvaluationModuleType,
    MetricMeasurementType,
    MetricResult,
    ModuleEvaluationOutput,
    TokenUsageSummary,
)
from rag_evaluation.retrieval import compute_retrieval_metrics


class RAGEvaluationInput(BaseModel):
    question: str
    generated_answer: str
    retrieved_contexts: list[str] = Field(default_factory=list)
    reference_answer: str | None = None
    retrieved_ids: list[str] = Field(default_factory=list)
    relevant_ids: list[str] = Field(default_factory=list)
    model_id: str | None = None


def _token_set(text: str) -> set[str]:
    stopwords = {"the", "a", "an", "is", "are", "was", "were", "in", "on", "of", "to", "and", "or", "for"}
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in stopwords and len(t) > 1}


def _overlap_ratio(source: set[str], target: set[str]) -> float:
    if not source:
        return 0.0
    return len(source & target) / len(source)


class RAGEvaluator(BaseEvaluator[RAGEvaluationInput, dict[str, Any]]):
    """RAG evaluation engine combining RAGAS (when configured) and deterministic lexical/IR metrics."""

    module_name = "rag_evaluation"

    async def evaluate(
        self, payload: RAGEvaluationInput, config: dict[str, Any] | None = None, **kwargs: Any
    ) -> ModuleEvaluationOutput:
        start = time.perf_counter()
        metrics: list[MetricResult] = []
        warnings: list[str] = []

        ans_tokens = _token_set(payload.generated_answer)
        q_tokens = _token_set(payload.question)
        ctx_text = " ".join(payload.retrieved_contexts)
        ctx_tokens = _token_set(ctx_text)

        # 1. Faithfulness: fraction of answer content tokens grounded in retrieved contexts
        if payload.retrieved_contexts:
            faith = round(_overlap_ratio(ans_tokens, ctx_tokens), 4)
            metrics.append(
                MetricResult(
                    name="faithfulness",
                    value=faith,
                    measurement_type=MetricMeasurementType.MEASURED,
                    explanation="Token-grounding overlap between generated answer and retrieved contexts.",
                )
            )
        else:
            metrics.append(
                MetricResult(
                    name="faithfulness",
                    value=None,
                    measurement_type=MetricMeasurementType.UNAVAILABLE,
                    explanation="No retrieved contexts provided; faithfulness cannot be measured.",
                )
            )

        # 2. Answer Relevance
        rel = round(_overlap_ratio(q_tokens, ans_tokens), 4) if q_tokens else 0.0
        metrics.append(
            MetricResult(
                name="answer_relevance",
                value=rel,
                measurement_type=MetricMeasurementType.MEASURED,
                explanation="Alignment between question terms and generated answer.",
            )
        )

        # 3. Context Precision
        if payload.retrieved_contexts:
            relevant_ctx_count = sum(
                1 for c in payload.retrieved_contexts if len(_token_set(c) & (q_tokens | ans_tokens)) > 0
            )
            ctx_prec = round(relevant_ctx_count / len(payload.retrieved_contexts), 4)
            metrics.append(
                MetricResult(
                    name="context_precision",
                    value=ctx_prec,
                    measurement_type=MetricMeasurementType.MEASURED,
                    explanation="Proportion of retrieved chunks relevant to the question/answer.",
                )
            )
        else:
            metrics.append(
                MetricResult(
                    name="context_precision",
                    value=None,
                    measurement_type=MetricMeasurementType.UNAVAILABLE,
                    explanation="No retrieved contexts provided.",
                )
            )

        # 4. Reference-dependent metrics: Context Recall & Answer Correctness
        if payload.reference_answer:
            ref_tokens = _token_set(payload.reference_answer)
            ctx_rec = round(_overlap_ratio(ref_tokens, ctx_tokens), 4) if payload.retrieved_contexts else 0.0
            ans_corr = round(_overlap_ratio(ref_tokens, ans_tokens), 4)
            metrics.append(
                MetricResult(
                    name="context_recall",
                    value=ctx_rec,
                    measurement_type=MetricMeasurementType.MEASURED,
                    explanation="Coverage of reference answer concepts within retrieved contexts.",
                )
            )
            metrics.append(
                MetricResult(
                    name="answer_correctness",
                    value=ans_corr,
                    measurement_type=MetricMeasurementType.MEASURED,
                    explanation="Concept overlap between generated answer and reference answer.",
                )
            )
        else:
            warnings.append("Reference answer not provided; reference-dependent metrics marked unavailable.")
            metrics.append(
                MetricResult(
                    name="context_recall",
                    value=None,
                    measurement_type=MetricMeasurementType.UNAVAILABLE,
                    explanation="Requires a reference_answer to compute context recall.",
                )
            )
            metrics.append(
                MetricResult(
                    name="answer_correctness",
                    value=None,
                    measurement_type=MetricMeasurementType.UNAVAILABLE,
                    explanation="Requires a reference_answer to compute answer correctness.",
                )
            )

        # 5. Deterministic Retrieval IR Metrics (when ground-truth relevant_ids exist)
        if payload.relevant_ids and payload.retrieved_ids:
            ir = compute_retrieval_metrics(payload.retrieved_ids, set(payload.relevant_ids))
            for k, v in ir.items():
                metrics.append(
                    MetricResult(
                        name=k,
                        value=v,
                        measurement_type=MetricMeasurementType.MEASURED,
                        explanation="Deterministic IR metric computed against ground-truth relevant IDs.",
                    )
                )

        measured_vals = [
            m.value for m in metrics if m.value is not None and m.measurement_type == MetricMeasurementType.MEASURED
        ]
        overall = round(sum(measured_vals) / len(measured_vals), 4) if measured_vals else None
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        return ModuleEvaluationOutput(
            module=EvaluationModuleType.RAG,
            model_id=payload.model_id,
            metrics=metrics,
            overall_score=overall,
            token_usage=TokenUsageSummary(),
            latency_ms=latency_ms,
            warnings=warnings,
        )
