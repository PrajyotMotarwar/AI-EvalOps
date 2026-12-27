from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_workspace_context, require_workspace_role
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.evaluations import (
    ClaimEvidence,
    EvaluationResult,
    EvaluationRun,
    ExtractedClaim,
    HallucinationResult,
    JudgeResult,
    JudgeRubric,
    RAGEvaluation,
)
from hallucination_detector import EvidencePassage, HallucinationDetector, HallucinationInput
from llm_judge import JudgeInput, JudgeMode, LLMJudgeEvaluator, RubricCriterion
from llm_judge.judge import JudgeModelSpec
from model_gateway import ModelProvider
from rag_evaluation import RAGEvaluationInput, RAGEvaluator

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["Evaluations"])


class RAGEvalRequest(BaseModel):
    project_id: str
    question: str
    generated_answer: str
    retrieved_contexts: list[str] = Field(default_factory=list)
    reference_answer: str | None = None
    knowledge_base_id: str | None = None
    model_id: str | None = None
    retrieved_ids: list[str] = Field(default_factory=list)
    relevant_ids: list[str] = Field(default_factory=list)


class HallucinationEvalRequest(BaseModel):
    project_id: str
    response_text: str
    source_passages: list[EvidencePassage] = Field(default_factory=list)
    model_id: str | None = None


class JudgeRubricCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = None
    criteria: list[RubricCriterion]
    scoring_scale_min: float = 1.0
    scoring_scale_max: float = 5.0
    passing_threshold: float = 3.5


class JudgeEvalRequest(BaseModel):
    project_id: str
    question: str
    response_a: str
    response_b: str | None = None
    reference_answer: str | None = None
    mode: JudgeMode = JudgeMode.POINTWISE
    rubric_id: str | None = None
    criteria: list[RubricCriterion] | None = None
    judge_provider: ModelProvider = ModelProvider.DETERMINISTIC_TEST
    judge_model: str = "judge-det-v1"
    check_position_bias: bool = False


@router.get("/evaluations")
async def list_evaluations(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    module: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(EvaluationRun).where(EvaluationRun.workspace_id == ctx.workspace_id)
    if module:
        stmt = stmt.where(EvaluationRun.module == module)
    if project_id:
        stmt = stmt.where(EvaluationRun.project_id == project_id)
    res = await db.execute(stmt.order_by(EvaluationRun.created_at.desc()).limit(limit))
    return [
        {
            "id": r.id,
            "project_id": r.project_id,
            "module": r.module,
            "status": r.status,
            "model_id": r.model_id,
            "overall_score": r.overall_score,
            "total_cases": r.total_cases,
            "completed_cases": r.completed_cases,
            "failed_cases": r.failed_cases,
            "created_at": r.created_at,
            "completed_at": r.completed_at,
        }
        for r in res.scalars().all()
    ]


@router.get("/evaluations/{run_id}")
async def get_evaluation_run(
    run_id: str,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(
        select(EvaluationRun).where(
            EvaluationRun.id == run_id, EvaluationRun.workspace_id == ctx.workspace_id
        )
    )
    run = res.scalar_one_or_none()
    if run is None:
        raise NotFoundError("EvaluationRun", run_id)

    metrics_res = await db.execute(
        select(EvaluationResult).where(EvaluationResult.evaluation_run_id == run.id)
    )
    metrics = [
        {
            "name": m.metric_name,
            "value": m.metric_value,
            "measurement_type": m.measurement_type,
            "explanation": m.explanation,
        }
        for m in metrics_res.scalars().all()
    ]
    return {
        "id": run.id,
        "workspace_id": run.workspace_id,
        "project_id": run.project_id,
        "module": run.module,
        "status": run.status,
        "model_id": run.model_id,
        "overall_score": run.overall_score,
        "metrics": metrics,
        "created_at": run.created_at,
        "completed_at": run.completed_at,
    }


@router.post("/evaluations/rag", status_code=status.HTTP_201_CREATED)
async def run_rag_evaluation(
    payload: RAGEvalRequest,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    evaluator = RAGEvaluator()
    now = datetime.now(UTC)
    out = await evaluator.evaluate(
        RAGEvaluationInput(
            question=payload.question,
            generated_answer=payload.generated_answer,
            retrieved_contexts=payload.retrieved_contexts,
            reference_answer=payload.reference_answer,
            retrieved_ids=payload.retrieved_ids,
            relevant_ids=payload.relevant_ids,
            model_id=payload.model_id,
        )
    )

    run = EvaluationRun(
        workspace_id=ctx.workspace_id,
        project_id=payload.project_id,
        module="rag",
        status="completed",
        model_id=payload.model_id,
        overall_score=out.overall_score,
        total_cases=1,
        completed_cases=1,
        started_at=now,
        completed_at=datetime.now(UTC),
        created_by=ctx.user.id,
    )
    db.add(run)
    await db.flush()

    for m in out.metrics:
        db.add(
            EvaluationResult(
                evaluation_run_id=run.id,
                metric_name=m.name,
                metric_value=m.value,
                measurement_type=m.measurement_type.value,
                explanation=m.explanation,
            )
        )

    mmap = out.metric_map()
    rag_rec = RAGEvaluation(
        workspace_id=ctx.workspace_id,
        evaluation_run_id=run.id,
        knowledge_base_id=payload.knowledge_base_id,
        question=payload.question,
        generated_answer=payload.generated_answer,
        reference_answer=payload.reference_answer,
        retrieved_contexts=[{"text": c} for c in payload.retrieved_contexts],
        faithfulness=mmap["faithfulness"].value if "faithfulness" in mmap else None,
        answer_relevance=mmap["answer_relevance"].value if "answer_relevance" in mmap else None,
        context_precision=mmap["context_precision"].value if "context_precision" in mmap else None,
        context_recall=mmap["context_recall"].value if "context_recall" in mmap else None,
        answer_correctness=mmap["answer_correctness"].value if "answer_correctness" in mmap else None,
    )
    db.add(rag_rec)
    await db.commit()
    return {"run_id": run.id, "output": out.model_dump()}


@router.post("/evaluations/hallucination", status_code=status.HTTP_201_CREATED)
async def run_hallucination_evaluation(
    payload: HallucinationEvalRequest,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    detector = HallucinationDetector()
    now = datetime.now(UTC)
    out = await detector.evaluate(
        HallucinationInput(
            response_text=payload.response_text,
            source_passages=payload.source_passages,
            model_id=payload.model_id,
        )
    )

    run = EvaluationRun(
        workspace_id=ctx.workspace_id,
        project_id=payload.project_id,
        module="hallucination",
        status="completed",
        model_id=payload.model_id,
        overall_score=out.overall_score,
        total_cases=1,
        completed_cases=1,
        started_at=now,
        completed_at=datetime.now(UTC),
        created_by=ctx.user.id,
    )
    db.add(run)
    await db.flush()

    for m in out.metrics:
        db.add(
            EvaluationResult(
                evaluation_run_id=run.id,
                metric_name=m.name,
                metric_value=m.value,
                measurement_type=m.measurement_type.value,
                explanation=m.explanation,
            )
        )

    mmap = out.metric_map()
    hal_rec = HallucinationResult(
        workspace_id=ctx.workspace_id,
        evaluation_run_id=run.id,
        response_text=payload.response_text,
        groundedness_score=mmap["groundedness_score"].value or 0.0,
        supported_rate=mmap["supported_claim_rate"].value or 0.0,
        contradicted_rate=mmap["contradicted_claim_rate"].value or 0.0,
        unsupported_rate=mmap["unsupported_claim_rate"].value or 0.0,
        uncertain_rate=mmap["uncertain_claim_rate"].value or 0.0,
        evidence_coverage=mmap["evidence_coverage"].value or 0.0,
    )
    db.add(hal_rec)
    await db.flush()

    for claim in out.artifacts.get("claims", []):
        ec = ExtractedClaim(
            hallucination_result_id=hal_rec.id,
            claim_index=claim["claim_index"],
            claim_text=claim["claim_text"],
            claim_type=claim["claim_type"],
            verdict=claim["verdict"],
            verification_method=claim["verification_method"],
            confidence=claim["confidence"],
            explanation=claim["explanation"],
        )
        db.add(ec)
        await db.flush()
        for ev in claim.get("supporting_evidence", []):
            db.add(
                ClaimEvidence(
                    extracted_claim_id=ec.id,
                    stance="supporting",
                    source_document=ev.get("source_document"),
                    page_number=ev.get("page_number"),
                    passage=ev["passage"],
                    similarity_score=ev.get("similarity_score"),
                )
            )
        for ev in claim.get("contradictory_evidence", []):
            db.add(
                ClaimEvidence(
                    extracted_claim_id=ec.id,
                    stance="contradictory",
                    source_document=ev.get("source_document"),
                    page_number=ev.get("page_number"),
                    passage=ev["passage"],
                    similarity_score=ev.get("similarity_score"),
                )
            )

    await db.commit()
    return {"run_id": run.id, "hallucination_result_id": hal_rec.id, "output": out.model_dump()}


@router.get("/judge-rubrics")
async def list_rubrics(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(JudgeRubric).where(JudgeRubric.workspace_id == ctx.workspace_id)
    )
    return [
        {
            "id": r.id,
            "name": r.name,
            "description": r.description,
            "criteria": r.criteria,
            "passing_threshold": r.passing_threshold,
        }
        for r in res.scalars().all()
    ]


@router.post("/judge-rubrics", status_code=status.HTTP_201_CREATED)
async def create_rubric(
    payload: JudgeRubricCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rubric = JudgeRubric(
        workspace_id=ctx.workspace_id,
        name=payload.name,
        description=payload.description,
        criteria=[c.model_dump() for c in payload.criteria],
        scoring_scale_min=payload.scoring_scale_min,
        scoring_scale_max=payload.scoring_scale_max,
        passing_threshold=payload.passing_threshold,
    )
    db.add(rubric)
    await db.commit()
    await db.refresh(rubric)
    return {"id": rubric.id, "name": rubric.name, "criteria": rubric.criteria}


@router.post("/evaluations/judge", status_code=status.HTTP_201_CREATED)
async def run_judge_evaluation(
    payload: JudgeEvalRequest,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    criteria = payload.criteria
    passing_threshold = 3.5
    if payload.rubric_id:
        r_res = await db.execute(
            select(JudgeRubric).where(
                JudgeRubric.id == payload.rubric_id, JudgeRubric.workspace_id == ctx.workspace_id
            )
        )
        rubric = r_res.scalar_one_or_none()
        if rubric is None:
            raise NotFoundError("JudgeRubric", payload.rubric_id)
        criteria = [RubricCriterion(**c) for c in rubric.criteria]
        passing_threshold = rubric.passing_threshold

    evaluator = LLMJudgeEvaluator()
    now = datetime.now(UTC)
    judge_in = JudgeInput(
        question=payload.question,
        response_a=payload.response_a,
        response_b=payload.response_b,
        reference_answer=payload.reference_answer,
        mode=payload.mode,
        judges=[
            JudgeModelSpec(provider=payload.judge_provider, model_identifier=payload.judge_model)
        ],
        check_position_bias=payload.check_position_bias,
    )
    if criteria:
        judge_in.criteria = criteria

    out = await evaluator.evaluate(judge_in)

    run = EvaluationRun(
        workspace_id=ctx.workspace_id,
        project_id=payload.project_id,
        module="judge",
        status="completed",
        model_id=payload.judge_model,
        overall_score=out.overall_score,
        total_cases=1,
        completed_cases=1,
        started_at=now,
        completed_at=datetime.now(UTC),
        created_by=ctx.user.id,
    )
    db.add(run)
    await db.flush()

    for m in out.metrics:
        db.add(
            EvaluationResult(
                evaluation_run_id=run.id,
                metric_name=m.name,
                metric_value=m.value,
                measurement_type=m.measurement_type.value,
                explanation=m.explanation,
            )
        )

    j_out = out.artifacts["judge_outputs"][0]
    jr = JudgeResult(
        workspace_id=ctx.workspace_id,
        evaluation_run_id=run.id,
        rubric_id=payload.rubric_id,
        mode=payload.mode.value,
        judge_model=payload.judge_model,
        aggregate_score=out.overall_score,
        passed=(out.overall_score or 0.0) >= passing_threshold,
        criterion_scores=[{"name": k, "score": v} for k, v in j_out["scores"].items()],
        winner=j_out.get("winner"),
        disagreement_score=out.metric_map()["judge_disagreement"].value,
        raw_output=out.artifacts,
    )
    db.add(jr)
    await db.commit()
    return {"run_id": run.id, "judge_result_id": jr.id, "output": out.model_dump()}
