from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class EvaluationRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "evaluation_runs"
    __table_args__ = (Index("ix_eval_runs_ws_proj", "workspace_id", "project_id"),)

    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    module: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True, nullable=False)
    model_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    dataset_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True
    )
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    overall_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class EvaluationTask(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "evaluation_tasks"

    evaluation_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    celery_task_id: Mapped[str | None] = mapped_column(String(100), index=True, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="queued", nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class EvaluationResult(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "evaluation_results"

    evaluation_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sample_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    metric_name: Mapped[str] = mapped_column(String(100), nullable=False)
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    measurement_type: Mapped[str] = mapped_column(String(20), default="measured", nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class RAGEvaluation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "rag_evaluations"

    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    evaluation_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    knowledge_base_id: Mapped[str | None] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="SET NULL"), nullable=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    generated_answer: Mapped[str] = mapped_column(Text, nullable=False)
    reference_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_contexts: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    faithfulness: Mapped[float | None] = mapped_column(Float, nullable=True)
    answer_relevance: Mapped[float | None] = mapped_column(Float, nullable=True)
    context_precision: Mapped[float | None] = mapped_column(Float, nullable=True)
    context_recall: Mapped[float | None] = mapped_column(Float, nullable=True)
    answer_correctness: Mapped[float | None] = mapped_column(Float, nullable=True)
    retrieval_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class HallucinationResult(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "hallucination_results"

    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    evaluation_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    response_text: Mapped[str] = mapped_column(Text, nullable=False)
    groundedness_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    supported_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    contradicted_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    unsupported_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    uncertain_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evidence_coverage: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)


class ExtractedClaim(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "extracted_claims"

    hallucination_result_id: Mapped[str] = mapped_column(
        ForeignKey("hallucination_results.id", ondelete="CASCADE"), index=True, nullable=False
    )
    claim_index: Mapped[int] = mapped_column(Integer, nullable=False)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[str] = mapped_column(String(40), default="factual", nullable=False)
    verdict: Mapped[str] = mapped_column(String(40), default="uncertain", nullable=False)
    verification_method: Mapped[str] = mapped_column(String(60), default="nli", nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)


class ClaimEvidence(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "claim_evidence"

    extracted_claim_id: Mapped[str] = mapped_column(
        ForeignKey("extracted_claims.id", ondelete="CASCADE"), index=True, nullable=False
    )
    stance: Mapped[str] = mapped_column(String(30), default="supporting", nullable=False)
    source_document: Mapped[str | None] = mapped_column(String(255), nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    passage: Mapped[str] = mapped_column(Text, nullable=False)
    similarity_score: Mapped[float | None] = mapped_column(Float, nullable=True)


class JudgeRubric(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "judge_rubrics"

    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    criteria: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    scoring_scale_min: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    scoring_scale_max: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    passing_threshold: Mapped[float] = mapped_column(Float, default=3.5, nullable=False)


class JudgeResult(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "judge_results"

    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    evaluation_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    rubric_id: Mapped[str | None] = mapped_column(
        ForeignKey("judge_rubrics.id", ondelete="SET NULL"), nullable=True
    )
    mode: Mapped[str] = mapped_column(String(40), default="pointwise", nullable=False)
    judge_model: Mapped[str] = mapped_column(String(200), nullable=False)
    aggregate_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    criterion_scores: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    winner: Mapped[str | None] = mapped_column(String(40), nullable=True)
    disagreement_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_output: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class HumanReview(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "human_reviews"

    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    evaluation_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), nullable=False)
    reviewer_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    original_verdict: Mapped[str | None] = mapped_column(String(100), nullable=True)
    corrected_verdict: Mapped[str | None] = mapped_column(String(100), nullable=True)
    original_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    corrected_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
