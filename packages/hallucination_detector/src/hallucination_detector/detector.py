from __future__ import annotations

import re
import time
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from evaluation_engine.interfaces import BaseEvaluator
from evaluation_engine.schemas import (
    EvaluationModuleType,
    MetricMeasurementType,
    MetricResult,
    ModuleEvaluationOutput,
)


class ClaimType(StrEnum):
    FACTUAL = "factual"
    OPINION = "opinion"
    RECOMMENDATION = "recommendation"
    SUBJECTIVE = "subjective"
    NON_VERIFIABLE = "non_verifiable"


class ClaimVerdict(StrEnum):
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    UNSUPPORTED = "unsupported"
    UNCERTAIN = "uncertain"
    NOT_VERIFIABLE = "not_verifiable"


class EvidencePassage(BaseModel):
    passage: str
    source_document: str | None = None
    page_number: int | None = None
    similarity_score: float | None = None


class ClaimRecord(BaseModel):
    claim_index: int
    claim_text: str
    claim_type: ClaimType
    verdict: ClaimVerdict
    verification_method: str
    confidence: float | None = None
    explanation: str
    supporting_evidence: list[EvidencePassage] = Field(default_factory=list)
    contradictory_evidence: list[EvidencePassage] = Field(default_factory=list)


class HallucinationInput(BaseModel):
    response_text: str
    source_passages: list[EvidencePassage] = Field(default_factory=list)
    model_id: str | None = None


_NEGATION_WORDS = {"not", "no", "never", "none", "neither", "cannot", "can't", "won't", "didn't", "isn't", "aren't"}
_OPINION_MARKERS = ("i think", "i believe", "in my opinion", "arguably", "best", "worst", "seems")
_RECOMMEND_MARKERS = ("you should", "we recommend", "consider ", "try to", "it is advisable")


def _tokens(text: str) -> set[str]:
    stop = {"the", "a", "an", "is", "are", "was", "were", "in", "on", "of", "to", "and", "or", "for", "that"}
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in stop and len(t) > 1}


def extract_atomic_claims(text: str) -> list[tuple[str, ClaimType]]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    claims: list[tuple[str, ClaimType]] = []
    for sent in sentences:
        lower = sent.lower()
        if any(m in lower for m in _RECOMMEND_MARKERS):
            ctype = ClaimType.RECOMMENDATION
        elif any(m in lower for m in _OPINION_MARKERS):
            ctype = ClaimType.OPINION
        elif sent.endswith("?"):
            ctype = ClaimType.NON_VERIFIABLE
        else:
            ctype = ClaimType.FACTUAL
        claims.append((sent, ctype))
    return claims


def _has_negation(text: str) -> bool:
    words = set(re.findall(r"[a-z']+", text.lower()))
    return bool(words & _NEGATION_WORDS)


class HallucinationDetector(BaseEvaluator[HallucinationInput, dict[str, Any]]):
    """Evidence-grounded hallucination detector with explicit claim classification and verification."""

    module_name = "hallucination_detector"

    async def evaluate(
        self, payload: HallucinationInput, config: dict[str, Any] | None = None, **kwargs: Any
    ) -> ModuleEvaluationOutput:
        start = time.perf_counter()
        raw_claims = extract_atomic_claims(payload.response_text)
        records: list[ClaimRecord] = []

        for idx, (claim_text, ctype) in enumerate(raw_claims):
            if ctype != ClaimType.FACTUAL:
                records.append(
                    ClaimRecord(
                        claim_index=idx,
                        claim_text=claim_text,
                        claim_type=ctype,
                        verdict=ClaimVerdict.NOT_VERIFIABLE,
                        verification_method="rule_classifier",
                        confidence=None,
                        explanation=f"Classified as {ctype.value}; not a factual claim.",
                    )
                )
                continue

            claim_toks = _tokens(claim_text)
            if not payload.source_passages or not claim_toks:
                records.append(
                    ClaimRecord(
                        claim_index=idx,
                        claim_text=claim_text,
                        claim_type=ctype,
                        verdict=ClaimVerdict.UNSUPPORTED,
                        verification_method="evidence_matcher",
                        confidence=None,
                        explanation="No source passages available to verify this factual claim (not marked false).",
                    )
                )
                continue

            # Score passages by lexical overlap
            scored: list[tuple[float, EvidencePassage]] = []
            for src in payload.source_passages:
                src_toks = _tokens(src.passage)
                overlap = len(claim_toks & src_toks) / len(claim_toks) if claim_toks else 0.0
                if overlap > 0:
                    scored.append(
                        (
                            overlap,
                            EvidencePassage(
                                passage=src.passage,
                                source_document=src.source_document,
                                page_number=src.page_number,
                                similarity_score=round(overlap, 4),
                            ),
                        )
                    )
            scored.sort(key=lambda x: x[0], reverse=True)
            top_ev = [item[1] for item in scored[:2]]
            best_overlap = scored[0][0] if scored else 0.0

            if best_overlap >= 0.45:
                claim_neg = _has_negation(claim_text)
                ev_neg = _has_negation(top_ev[0].passage)
                if claim_neg != ev_neg:
                    records.append(
                        ClaimRecord(
                            claim_index=idx,
                            claim_text=claim_text,
                            claim_type=ctype,
                            verdict=ClaimVerdict.CONTRADICTED,
                            verification_method="lexical_nli_heuristic",
                            confidence=round(best_overlap, 4),
                            explanation="Negation polarity mismatch with high-overlap source passage.",
                            contradictory_evidence=top_ev,
                        )
                    )
                else:
                    records.append(
                        ClaimRecord(
                            claim_index=idx,
                            claim_text=claim_text,
                            claim_type=ctype,
                            verdict=ClaimVerdict.SUPPORTED,
                            verification_method="lexical_nli_heuristic",
                            confidence=round(best_overlap, 4),
                            explanation="Claim concepts are grounded in retrieved source passage.",
                            supporting_evidence=top_ev,
                        )
                    )
            elif best_overlap >= 0.2:
                records.append(
                    ClaimRecord(
                        claim_index=idx,
                        claim_text=claim_text,
                        claim_type=ctype,
                        verdict=ClaimVerdict.UNCERTAIN,
                        verification_method="lexical_nli_heuristic",
                        confidence=round(best_overlap, 4),
                        explanation="Partial overlap with source passages; requires human or deeper NLI review.",
                        supporting_evidence=top_ev,
                    )
                )
            else:
                records.append(
                    ClaimRecord(
                        claim_index=idx,
                        claim_text=claim_text,
                        claim_type=ctype,
                        verdict=ClaimVerdict.UNSUPPORTED,
                        verification_method="lexical_nli_heuristic",
                        confidence=round(1.0 - best_overlap, 4),
                        explanation="No sufficient supporting evidence found in source passages (not automatically false).",
                    )
                )

        factual = [r for r in records if r.claim_type == ClaimType.FACTUAL]
        denom = len(factual) or 1
        supported_rate = round(sum(1 for r in factual if r.verdict == ClaimVerdict.SUPPORTED) / denom, 4)
        contradicted_rate = round(sum(1 for r in factual if r.verdict == ClaimVerdict.CONTRADICTED) / denom, 4)
        unsupported_rate = round(sum(1 for r in factual if r.verdict == ClaimVerdict.UNSUPPORTED) / denom, 4)
        uncertain_rate = round(sum(1 for r in factual if r.verdict == ClaimVerdict.UNCERTAIN) / denom, 4)
        evidence_coverage = round(
            sum(1 for r in factual if r.supporting_evidence or r.contradictory_evidence) / denom, 4
        )
        groundedness_score = supported_rate if factual else 1.0

        metrics = [
            MetricResult(
                name="groundedness_score",
                value=groundedness_score,
                measurement_type=MetricMeasurementType.MEASURED,
                explanation="supported_factual_claims / total_factual_claims",
            ),
            MetricResult(
                name="supported_claim_rate",
                value=supported_rate,
                measurement_type=MetricMeasurementType.MEASURED,
                explanation="Fraction of factual claims supported by evidence.",
            ),
            MetricResult(
                name="contradicted_claim_rate",
                value=contradicted_rate,
                measurement_type=MetricMeasurementType.MEASURED,
                explanation="Fraction of factual claims contradicted by evidence.",
            ),
            MetricResult(
                name="unsupported_claim_rate",
                value=unsupported_rate,
                measurement_type=MetricMeasurementType.MEASURED,
                explanation="Fraction of factual claims lacking supporting evidence.",
            ),
            MetricResult(
                name="uncertain_claim_rate",
                value=uncertain_rate,
                measurement_type=MetricMeasurementType.MEASURED,
                explanation="Fraction of factual claims with partial/ambiguous evidence.",
            ),
            MetricResult(
                name="evidence_coverage",
                value=evidence_coverage,
                measurement_type=MetricMeasurementType.MEASURED,
                explanation="Fraction of factual claims linked to at least one evidence passage.",
            ),
        ]

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return ModuleEvaluationOutput(
            module=EvaluationModuleType.HALLUCINATION,
            model_id=payload.model_id,
            metrics=metrics,
            overall_score=groundedness_score,
            latency_ms=latency_ms,
            artifacts={"claims": [c.model_dump() for c in records]},
        )


def compute_labeled_verification_metrics(
    predicted: list[str], actual: list[str], positive_label: str = "contradicted"
) -> dict[str, float]:
    """Compute accuracy, precision, recall, F1 on labeled hallucination datasets."""
    if not predicted or len(predicted) != len(actual):
        return {}
    correct = sum(1 for p, a in zip(predicted, actual, strict=True) if p == a)
    tp = sum(1 for p, a in zip(predicted, actual, strict=True) if p == positive_label and a == positive_label)
    fp = sum(1 for p, a in zip(predicted, actual, strict=True) if p == positive_label and a != positive_label)
    fn = sum(1 for p, a in zip(predicted, actual, strict=True) if p != positive_label and a == positive_label)
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return {
        "accuracy": round(correct / len(actual), 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }
