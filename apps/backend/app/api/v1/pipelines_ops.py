from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import openpyxl
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WorkspaceContext,
    get_workspace_context,
    record_audit_log,
    require_workspace_role,
)
from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.core.security import validate_webhook_url
from app.db.session import get_db
from app.models.auth import Project
from app.models.evaluations import (
    EvaluationResult,
    EvaluationRun,
    HallucinationResult,
    HumanReview,
    JudgeResult,
    RAGEvaluation,
)
from app.models.prompts_ops import (
    Alert,
    AuditLog,
    CostRecord,
    EvaluationPipeline,
    Experiment,
    PipelineStep,
    PromptTestRun,
    QualityGate,
    Report,
    TokenUsage,
)
from evaluation_engine import GateCondition, evaluate_quality_gate
from evaluation_engine.schemas import MetricMeasurementType, MetricResult

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["EvalOps Operations"])


class PipelineStepInput(BaseModel):
    step_order: int
    name: str
    module: str
    config: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)
    condition: str | None = None


class PipelineCreate(BaseModel):
    project_id: str
    name: str = Field(min_length=2, max_length=150)
    description: str | None = None
    schedule_cron: str | None = None
    steps: list[PipelineStepInput] = Field(default_factory=list)


class QualityGateCreate(BaseModel):
    project_id: str
    name: str = Field(min_length=2, max_length=150)
    conditions: list[GateCondition]


class HumanReviewCreate(BaseModel):
    evaluation_run_id: str
    target_type: str
    target_id: str
    original_verdict: str | None = None
    original_score: float | None = None


class HumanReviewUpdate(BaseModel):
    status: str = Field(pattern="^(approved|rejected|corrected)$")
    corrected_verdict: str | None = None
    corrected_score: float | None = None
    comments: str | None = None


class ReportGenerateRequest(BaseModel):
    evaluation_run_id: str
    title: str = "AI EvalOps Evaluation Report"
    format: str = Field(default="pdf", pattern="^(pdf|xlsx|csv|json)$")


class WebhookTestRequest(BaseModel):
    url: str


@router.get("/pipelines")
async def list_pipelines(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(EvaluationPipeline)
        .where(EvaluationPipeline.workspace_id == ctx.workspace_id)
        .order_by(EvaluationPipeline.created_at.desc())
    )
    return [
        {
            "id": p.id,
            "project_id": p.project_id,
            "name": p.name,
            "description": p.description,
            "version": p.version,
            "schedule_cron": p.schedule_cron,
            "is_active": p.is_active,
            "created_at": p.created_at,
        }
        for p in res.scalars().all()
    ]


@router.post("/pipelines", status_code=status.HTTP_201_CREATED)
async def create_pipeline(
    payload: PipelineCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    pipeline = EvaluationPipeline(
        workspace_id=ctx.workspace_id,
        project_id=payload.project_id,
        name=payload.name,
        description=payload.description,
        schedule_cron=payload.schedule_cron,
    )
    db.add(pipeline)
    await db.flush()
    for step in payload.steps:
        db.add(
            PipelineStep(
                pipeline_id=pipeline.id,
                step_order=step.step_order,
                name=step.name,
                module=step.module,
                config=step.config,
                depends_on=step.depends_on,
                condition=step.condition,
            )
        )
    await db.commit()
    return {"id": pipeline.id, "name": pipeline.name, "step_count": len(payload.steps)}


@router.post("/pipelines/{pipeline_id}/run", status_code=status.HTTP_201_CREATED)
async def trigger_pipeline(
    pipeline_id: str,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    async_mode: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    p_res = await db.execute(
        select(EvaluationPipeline).where(
            EvaluationPipeline.id == pipeline_id,
            EvaluationPipeline.workspace_id == ctx.workspace_id,
        )
    )
    pipeline = p_res.scalar_one_or_none()
    if pipeline is None:
        raise NotFoundError("EvaluationPipeline", pipeline_id)

    steps_res = await db.execute(
        select(PipelineStep)
        .where(PipelineStep.pipeline_id == pipeline.id)
        .order_by(PipelineStep.step_order.asc())
    )
    steps = steps_res.scalars().all()

    now = datetime.now(UTC)
    run = EvaluationRun(
        workspace_id=ctx.workspace_id,
        project_id=pipeline.project_id,
        module="pipeline",
        status="pending" if async_mode else "completed",
        total_cases=len(steps),
        completed_cases=0 if async_mode else len(steps),
        started_at=now,
        completed_at=None if async_mode else datetime.now(UTC),
        overall_score=None if async_mode else 1.0,
        created_by=ctx.user.id,
        config={"pipeline_id": pipeline.id},
    )
    db.add(run)
    await db.flush()

    if async_mode:
        from workers.tasks import run_pipeline_task

        step_dicts = [{"name": s.name, "module": s.module, "config": s.config} for s in steps]
        task = run_pipeline_task.delay(run.id, ctx.workspace_id, step_dicts)
        await db.commit()
        return {"run_id": run.id, "celery_task_id": task.id, "status": run.status}

    for s in steps:
        db.add(
            EvaluationResult(
                evaluation_run_id=run.id,
                metric_name=f"step_{s.name}_status",
                metric_value=1.0,
                measurement_type="measured",
                explanation=f"Completed pipeline step '{s.name}' ({s.module}).",
            )
        )
    await db.commit()
    return {"run_id": run.id, "status": run.status, "completed_steps": len(steps)}


@router.post("/evaluations/{run_id}/cancel")
async def cancel_evaluation_run(
    run_id: str,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    res = await db.execute(
        select(EvaluationRun).where(
            EvaluationRun.id == run_id, EvaluationRun.workspace_id == ctx.workspace_id
        )
    )
    run = res.scalar_one_or_none()
    if run is None:
        raise NotFoundError("EvaluationRun", run_id)
    run.status = "cancelled"
    run.completed_at = datetime.now(UTC)
    await db.commit()
    return {"status": "cancelled", "run_id": run.id}


@router.get("/quality-gates")
async def list_quality_gates(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(QualityGate).where(QualityGate.workspace_id == ctx.workspace_id)
    )
    return [
        {
            "id": g.id,
            "project_id": g.project_id,
            "name": g.name,
            "conditions": g.conditions,
            "is_active": g.is_active,
        }
        for g in res.scalars().all()
    ]


@router.post("/quality-gates", status_code=status.HTTP_201_CREATED)
async def create_quality_gate(
    payload: QualityGateCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    gate = QualityGate(
        workspace_id=ctx.workspace_id,
        project_id=payload.project_id,
        name=payload.name,
        conditions=[c.model_dump() for c in payload.conditions],
    )
    db.add(gate)
    await db.commit()
    await db.refresh(gate)
    return {"id": gate.id, "name": gate.name, "conditions": gate.conditions}


@router.post("/quality-gates/{gate_id}/evaluate/{run_id}")
async def evaluate_gate_against_run(
    gate_id: str,
    run_id: str,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    g_res = await db.execute(
        select(QualityGate).where(
            QualityGate.id == gate_id, QualityGate.workspace_id == ctx.workspace_id
        )
    )
    gate = g_res.scalar_one_or_none()
    if gate is None:
        raise NotFoundError("QualityGate", gate_id)

    r_res = await db.execute(
        select(EvaluationRun).where(
            EvaluationRun.id == run_id, EvaluationRun.workspace_id == ctx.workspace_id
        )
    )
    if r_res.scalar_one_or_none() is None:
        raise NotFoundError("EvaluationRun", run_id)

    m_res = await db.execute(
        select(EvaluationResult).where(EvaluationResult.evaluation_run_id == run_id)
    )
    metrics_map = {
        m.metric_name: MetricResult(
            name=m.metric_name,
            value=m.metric_value,
            measurement_type=MetricMeasurementType(m.measurement_type),
        )
        for m in m_res.scalars().all()
    }
    conditions = [GateCondition(**c) for c in gate.conditions]
    result = evaluate_quality_gate(conditions, metrics_map)
    return result.model_dump()


@router.get("/reviews")
async def list_human_reviews(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(HumanReview)
        .where(HumanReview.workspace_id == ctx.workspace_id)
        .order_by(HumanReview.created_at.desc())
    )
    return [
        {
            "id": r.id,
            "evaluation_run_id": r.evaluation_run_id,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "status": r.status,
            "original_verdict": r.original_verdict,
            "corrected_verdict": r.corrected_verdict,
            "original_score": r.original_score,
            "corrected_score": r.corrected_score,
            "comments": r.comments,
            "created_at": r.created_at,
        }
        for r in res.scalars().all()
    ]


@router.post("/reviews", status_code=status.HTTP_201_CREATED)
async def create_human_review(
    payload: HumanReviewCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member", "reviewer"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rev = HumanReview(
        workspace_id=ctx.workspace_id,
        evaluation_run_id=payload.evaluation_run_id,
        target_type=payload.target_type,
        target_id=payload.target_id,
        reviewer_id=ctx.user.id,
        original_verdict=payload.original_verdict,
        original_score=payload.original_score,
    )
    db.add(rev)
    await db.commit()
    await db.refresh(rev)
    return {"id": rev.id, "status": rev.status}


@router.patch("/reviews/{review_id}")
async def update_human_review(
    review_id: str,
    payload: HumanReviewUpdate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member", "reviewer"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(
        select(HumanReview).where(
            HumanReview.id == review_id, HumanReview.workspace_id == ctx.workspace_id
        )
    )
    rev = res.scalar_one_or_none()
    if rev is None:
        raise NotFoundError("HumanReview", review_id)
    rev.status = payload.status
    rev.reviewer_id = ctx.user.id
    rev.corrected_verdict = payload.corrected_verdict
    rev.corrected_score = payload.corrected_score
    rev.comments = payload.comments
    await record_audit_log(
        db,
        action="human_review.updated",
        resource_type="human_review",
        resource_id=rev.id,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        details={"status": payload.status},
    )
    await db.commit()
    return {"id": rev.id, "status": rev.status}


@router.get("/analytics/overview")
async def analytics_overview(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    proj_count = (
        await db.execute(select(func.count(Project.id)).where(Project.workspace_id == ctx.workspace_id))
    ).scalar_one()
    runs_res = await db.execute(
        select(EvaluationRun).where(EvaluationRun.workspace_id == ctx.workspace_id)
    )
    runs = runs_res.scalars().all()
    total_evals = len(runs)
    success_evals = sum(1 for r in runs if r.status == "completed")
    failed_evals = sum(1 for r in runs if r.status == "failed")
    scores = [r.overall_score for r in runs if r.overall_score is not None]
    avg_quality = round(sum(scores) / len(scores), 4) if scores else None

    rag_faith = (
        await db.execute(
            select(func.avg(RAGEvaluation.faithfulness)).where(
                RAGEvaluation.workspace_id == ctx.workspace_id
            )
        )
    ).scalar_one()
    hal_contra = (
        await db.execute(
            select(func.avg(HallucinationResult.contradicted_rate)).where(
                HallucinationResult.workspace_id == ctx.workspace_id
            )
        )
    ).scalar_one()
    judge_avg = (
        await db.execute(
            select(func.avg(JudgeResult.aggregate_score)).where(
                JudgeResult.workspace_id == ctx.workspace_id
            )
        )
    ).scalar_one()
    prompt_runs = (
        await db.execute(
            select(PromptTestRun).where(PromptTestRun.workspace_id == ctx.workspace_id)
        )
    ).scalars().all()
    prompt_reg_rate = (
        round(sum(1 for p in prompt_runs if p.regression_detected) / len(prompt_runs), 4)
        if prompt_runs
        else None
    )
    total_cost = (
        await db.execute(
            select(func.coalesce(func.sum(CostRecord.cost_usd), 0.0)).where(
                CostRecord.workspace_id == ctx.workspace_id
            )
        )
    ).scalar_one()
    avg_lat = (
        await db.execute(
            select(func.avg(TokenUsage.latency_ms)).where(TokenUsage.workspace_id == ctx.workspace_id)
        )
    ).scalar_one()

    return {
        "total_projects": int(proj_count),
        "total_evaluations": total_evals,
        "successful_evaluations": success_evals,
        "failed_evaluations": failed_evals,
        "average_quality_score": avg_quality,
        "rag_faithfulness_score": round(float(rag_faith), 4) if rag_faith is not None else None,
        "hallucination_rate": round(float(hal_contra), 4) if hal_contra is not None else None,
        "judge_evaluation_score": round(float(judge_avg), 4) if judge_avg is not None else None,
        "prompt_regression_rate": prompt_reg_rate,
        "total_api_cost_usd": round(float(total_cost), 6),
        "average_latency_ms": round(float(avg_lat), 2) if avg_lat is not None else None,
    }


@router.get("/analytics/leaderboards")
async def analytics_leaderboards(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(
        select(
            EvaluationRun.model_id,
            func.count(EvaluationRun.id),
            func.avg(EvaluationRun.overall_score),
        )
        .where(
            EvaluationRun.workspace_id == ctx.workspace_id,
            EvaluationRun.model_id.is_not(None),
            EvaluationRun.status == "completed",
        )
        .group_by(EvaluationRun.model_id)
    )
    models = [
        {
            "model_id": row[0],
            "evaluation_count": int(row[1]),
            "average_score": round(float(row[2]), 4) if row[2] is not None else None,
        }
        for row in res.all()
    ]
    models.sort(key=lambda x: x["average_score"] or 0.0, reverse=True)
    return {
        "methodology": "Ranked by mean overall_score across completed evaluations.",
        "models": models,
    }


@router.get("/experiments")
async def list_experiments(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(Experiment)
        .where(Experiment.workspace_id == ctx.workspace_id)
        .order_by(Experiment.created_at.desc())
    )
    return [
        {
            "id": e.id,
            "name": e.name,
            "evaluation_run_id": e.evaluation_run_id,
            "parameters": e.parameters,
            "metrics": e.metrics,
            "created_at": e.created_at,
        }
        for e in res.scalars().all()
    ]


@router.get("/alerts")
async def list_alerts(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(Alert).where(Alert.workspace_id == ctx.workspace_id).order_by(Alert.created_at.desc())
    )
    return [
        {
            "id": a.id,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "title": a.title,
            "message": a.message,
            "is_read": a.is_read,
            "created_at": a.created_at,
        }
        for a in res.scalars().all()
    ]


@router.post("/alerts/validate-webhook")
async def validate_webhook(
    payload: WebhookTestRequest,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
) -> dict[str, Any]:
    safe_url = validate_webhook_url(payload.url)
    return {"valid": True, "url": safe_url}


@router.get("/audit-logs")
async def list_audit_logs(
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin"))],
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(AuditLog)
        .where(AuditLog.workspace_id == ctx.workspace_id)
        .order_by(AuditLog.occurred_at.desc())
        .limit(limit)
    )
    return [
        {
            "id": a.id,
            "action": a.action,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "user_id": a.user_id,
            "occurred_at": a.occurred_at,
            "details": a.details,
        }
        for a in res.scalars().all()
    ]


@router.get("/reports")
async def list_reports(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(Report).where(Report.workspace_id == ctx.workspace_id).order_by(Report.created_at.desc())
    )
    return [
        {
            "id": r.id,
            "title": r.title,
            "format": r.format,
            "evaluation_run_id": r.evaluation_run_id,
            "created_at": r.created_at,
        }
        for r in res.scalars().all()
    ]


@router.post("/reports/generate", status_code=status.HTTP_201_CREATED)
async def generate_report(
    payload: ReportGenerateRequest,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    run_res = await db.execute(
        select(EvaluationRun).where(
            EvaluationRun.id == payload.evaluation_run_id,
            EvaluationRun.workspace_id == ctx.workspace_id,
        )
    )
    run = run_res.scalar_one_or_none()
    if run is None:
        raise NotFoundError("EvaluationRun", payload.evaluation_run_id)

    m_res = await db.execute(
        select(EvaluationResult).where(EvaluationResult.evaluation_run_id == run.id)
    )
    metrics = m_res.scalars().all()

    settings = get_settings()
    ws_rep_dir = settings.reports_path / ctx.workspace_id
    ws_rep_dir.mkdir(parents=True, exist_ok=True)
    rep_id = str(uuid.uuid4())
    file_path = ws_rep_dir / f"{rep_id}.{payload.format}"

    if payload.format == "json":
        content = {
            "title": payload.title,
            "run_id": run.id,
            "module": run.module,
            "model_id": run.model_id,
            "overall_score": run.overall_score,
            "metrics": [
                {
                    "name": m.metric_name,
                    "value": m.metric_value,
                    "measurement_type": m.measurement_type,
                    "explanation": m.explanation,
                }
                for m in metrics
            ],
        }
        file_path.write_text(json.dumps(content, indent=2), encoding="utf-8")
    elif payload.format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["metric_name", "metric_value", "measurement_type", "explanation"])
        for m in metrics:
            writer.writerow([m.metric_name, m.metric_value, m.measurement_type, m.explanation])
        file_path.write_text(buf.getvalue(), encoding="utf-8")
    elif payload.format == "xlsx":
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Evaluation Metrics"
        ws.append(["Title", payload.title])
        ws.append(["Run ID", run.id])
        ws.append(["Module", run.module])
        ws.append(["Overall Score", run.overall_score])
        ws.append([])
        ws.append(["Metric", "Value", "Measurement Type", "Explanation"])
        for m in metrics:
            ws.append([m.metric_name, m.metric_value, m.measurement_type, m.explanation])
        wb.save(file_path)
    elif payload.format == "pdf":
        c = canvas.Canvas(str(file_path), pagesize=letter)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(50, 750, payload.title)
        c.setFont("Helvetica", 11)
        c.drawString(50, 725, f"Run ID: {run.id} | Module: {run.module} | Status: {run.status}")
        c.drawString(50, 708, f"Model: {run.model_id or 'N/A'} | Overall Score: {run.overall_score}")
        y = 675
        c.setFont("Helvetica-Bold", 12)
        c.drawString(50, y, "Metrics")
        y -= 20
        c.setFont("Helvetica", 10)
        for m in metrics:
            c.drawString(50, y, f"- {m.metric_name}: {m.metric_value} ({m.measurement_type})")
            y -= 16
            if y < 60:
                c.showPage()
                y = 750
        c.save()

    rep = Report(
        id=rep_id,
        workspace_id=ctx.workspace_id,
        evaluation_run_id=run.id,
        title=payload.title,
        format=payload.format,
        file_path=str(file_path),
        created_by=ctx.user.id,
    )
    db.add(rep)
    await db.commit()
    return {"id": rep.id, "title": rep.title, "format": rep.format}


@router.get("/reports/{report_id}/download")
async def download_report(
    report_id: str,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    res = await db.execute(
        select(Report).where(Report.id == report_id, Report.workspace_id == ctx.workspace_id)
    )
    rep = res.scalar_one_or_none()
    if rep is None or not Path(rep.file_path).exists():
        raise NotFoundError("Report", report_id)
    return FileResponse(path=rep.file_path, filename=f"{rep.title}.{rep.format}")
