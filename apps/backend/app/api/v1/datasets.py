from __future__ import annotations

import csv
import hashlib
import io
import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WorkspaceContext,
    get_workspace_context,
    record_audit_log,
    require_workspace_role,
)
from app.core.exceptions import NotFoundError, ValidationError
from app.db.session import get_db
from app.models.data import Dataset, DatasetSample, DatasetVersion
from app.schemas.models_datasets import (
    DatasetCreate,
    DatasetResponse,
    DatasetSampleInput,
    DatasetSampleResponse,
    DatasetVersionResponse,
)

router = APIRouter(prefix="/workspaces/{workspace_id}/datasets", tags=["Datasets"])


def _compute_checksum(samples: list[dict[str, Any]]) -> str:
    canonical = json.dumps(samples, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _parse_uploaded_samples(filename: str, raw_bytes: bytes) -> list[DatasetSampleInput]:
    text = raw_bytes.decode("utf-8-sig")
    lower = filename.lower()
    rows: list[dict[str, Any]] = []

    if lower.endswith(".json"):
        parsed = json.loads(text)
        if isinstance(parsed, dict) and "samples" in parsed:
            rows = parsed["samples"]
        elif isinstance(parsed, list):
            rows = parsed
        else:
            raise ValidationError("JSON dataset must be a list of objects or contain 'samples'.")
    elif lower.endswith(".jsonl"):
        for line in text.splitlines():
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    elif lower.endswith(".csv"):
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
    else:
        raise ValidationError("Unsupported dataset format. Supported formats: .csv, .json, .jsonl")

    samples: list[DatasetSampleInput] = []
    for idx, row in enumerate(rows):
        question = (
            row.get("input_question")
            or row.get("question")
            or row.get("input")
            or row.get("prompt")
        )
        if not question:
            raise ValidationError(f"Row {idx} is missing 'input_question' (or 'question'/'input').")

        def _ensure_list(val: Any) -> list[str]:
            if val is None or val == "":
                return []
            if isinstance(val, list):
                return [str(x) for x in val]
            if isinstance(val, str):
                try:
                    decoded = json.loads(val)
                    if isinstance(decoded, list):
                        return [str(x) for x in decoded]
                except Exception:
                    pass
                return [val]
            return [str(val)]

        samples.append(
            DatasetSampleInput(
                input_question=str(question),
                expected_answer=row.get("expected_answer") or row.get("ground_truth") or row.get("answer"),
                generated_answer=row.get("generated_answer") or row.get("prediction"),
                retrieved_context=_ensure_list(row.get("retrieved_context") or row.get("contexts")),
                reference_context=_ensure_list(row.get("reference_context")),
                source_document_ids=_ensure_list(row.get("source_document_ids")),
                expected_output_format=row.get("expected_output_format"),
                sample_metadata={
                    k: v
                    for k, v in row.items()
                    if k
                    not in {
                        "input_question",
                        "question",
                        "input",
                        "prompt",
                        "expected_answer",
                        "ground_truth",
                        "answer",
                        "generated_answer",
                        "prediction",
                        "retrieved_context",
                        "contexts",
                        "reference_context",
                        "source_document_ids",
                        "expected_output_format",
                    }
                },
            )
        )
    return samples


async def _create_version(
    db: AsyncSession, dataset_id: str, samples: list[DatasetSampleInput]
) -> DatasetVersion:
    max_v_res = await db.execute(
        select(func.coalesce(func.max(DatasetVersion.version_number), 0)).where(
            DatasetVersion.dataset_id == dataset_id
        )
    )
    next_version = int(max_v_res.scalar_one()) + 1
    serialized = [s.model_dump() for s in samples]
    summary = {
        "has_expected_answer": sum(1 for s in samples if s.expected_answer),
        "has_generated_answer": sum(1 for s in samples if s.generated_answer),
        "has_retrieved_context": sum(1 for s in samples if s.retrieved_context),
    }
    version = DatasetVersion(
        dataset_id=dataset_id,
        version_number=next_version,
        sample_count=len(samples),
        schema_summary=summary,
        checksum=_compute_checksum(serialized),
    )
    db.add(version)
    await db.flush()

    for idx, s in enumerate(samples):
        db.add(
            DatasetSample(
                dataset_version_id=version.id,
                sample_index=idx,
                input_question=s.input_question,
                expected_answer=s.expected_answer,
                generated_answer=s.generated_answer,
                retrieved_context=s.retrieved_context,
                reference_context=s.reference_context,
                source_document_ids=s.source_document_ids,
                evaluation_criteria=s.evaluation_criteria,
                expected_output_format=s.expected_output_format,
                sample_metadata=s.sample_metadata,
            )
        )
    return version


@router.get("", response_model=list[DatasetResponse])
async def list_datasets(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    project_id: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[DatasetResponse]:
    stmt = select(Dataset).where(Dataset.workspace_id == ctx.workspace_id)
    if project_id:
        stmt = stmt.where(Dataset.project_id == project_id)
    res = await db.execute(stmt.order_by(Dataset.created_at.desc()))
    return [DatasetResponse.model_validate(d) for d in res.scalars().all()]


@router.post("", response_model=DatasetResponse, status_code=status.HTTP_201_CREATED)
async def create_dataset(
    payload: DatasetCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> DatasetResponse:
    ds = Dataset(
        workspace_id=ctx.workspace_id,
        project_id=payload.project_id,
        name=payload.name,
        description=payload.description,
        source_type=payload.source_type,
        created_by=ctx.user.id,
    )
    db.add(ds)
    await db.flush()
    if payload.samples:
        await _create_version(db, ds.id, payload.samples)

    await record_audit_log(
        db,
        action="dataset.created",
        resource_type="dataset",
        resource_id=ds.id,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
    )
    await db.commit()
    await db.refresh(ds)
    return DatasetResponse.model_validate(ds)


@router.post("/upload", response_model=dict[str, Any], status_code=status.HTTP_201_CREATED)
async def upload_dataset_file(
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    project_id: str = Form(...),
    name: str = Form(...),
    description: str | None = Form(default=None),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    raw_bytes = await file.read()
    samples = _parse_uploaded_samples(file.filename or "dataset.json", raw_bytes)
    ds = Dataset(
        workspace_id=ctx.workspace_id,
        project_id=project_id,
        name=name,
        description=description,
        source_type="file_upload",
        created_by=ctx.user.id,
    )
    db.add(ds)
    await db.flush()
    version = await _create_version(db, ds.id, samples)
    await db.commit()
    await db.refresh(ds)
    await db.refresh(version)
    return {
        "dataset": DatasetResponse.model_validate(ds).model_dump(),
        "version": DatasetVersionResponse.model_validate(version).model_dump(),
    }


@router.get("/{dataset_id}/versions", response_model=list[DatasetVersionResponse])
async def list_dataset_versions(
    dataset_id: str,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[DatasetVersionResponse]:
    ds_res = await db.execute(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.workspace_id == ctx.workspace_id)
    )
    if ds_res.scalar_one_or_none() is None:
        raise NotFoundError("Dataset", dataset_id)

    res = await db.execute(
        select(DatasetVersion)
        .where(DatasetVersion.dataset_id == dataset_id)
        .order_by(DatasetVersion.version_number.desc())
    )
    return [DatasetVersionResponse.model_validate(v) for v in res.scalars().all()]


@router.post("/{dataset_id}/versions", response_model=DatasetVersionResponse, status_code=status.HTTP_201_CREATED)
async def create_dataset_version(
    dataset_id: str,
    samples: list[DatasetSampleInput],
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> DatasetVersionResponse:
    ds_res = await db.execute(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.workspace_id == ctx.workspace_id)
    )
    if ds_res.scalar_one_or_none() is None:
        raise NotFoundError("Dataset", dataset_id)

    version = await _create_version(db, dataset_id, samples)
    await db.commit()
    await db.refresh(version)
    return DatasetVersionResponse.model_validate(version)


@router.get("/{dataset_id}/versions/{version_id}/samples", response_model=list[DatasetSampleResponse])
async def list_dataset_samples(
    dataset_id: str,
    version_id: str,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    q: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[DatasetSampleResponse]:
    ds_res = await db.execute(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.workspace_id == ctx.workspace_id)
    )
    if ds_res.scalar_one_or_none() is None:
        raise NotFoundError("Dataset", dataset_id)

    stmt = select(DatasetSample).where(DatasetSample.dataset_version_id == version_id)
    if q:
        stmt = stmt.where(DatasetSample.input_question.ilike(f"%{q}%"))
    stmt = stmt.order_by(DatasetSample.sample_index.asc()).offset(offset).limit(limit)
    res = await db.execute(stmt)
    return [DatasetSampleResponse.model_validate(s) for s in res.scalars().all()]


@router.get("/{dataset_id}/versions/{version_id}/export")
async def export_dataset_version(
    dataset_id: str,
    version_id: str,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    format: str = Query(default="json", pattern="^(json|csv)$"),
    db: AsyncSession = Depends(get_db),
) -> Response:
    ds_res = await db.execute(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.workspace_id == ctx.workspace_id)
    )
    if ds_res.scalar_one_or_none() is None:
        raise NotFoundError("Dataset", dataset_id)

    res = await db.execute(
        select(DatasetSample)
        .where(DatasetSample.dataset_version_id == version_id)
        .order_by(DatasetSample.sample_index.asc())
    )
    samples = [DatasetSampleResponse.model_validate(s).model_dump() for s in res.scalars().all()]
    if format == "csv":
        buf = io.StringIO()
        fieldnames = ["sample_index", "input_question", "expected_answer", "generated_answer"]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for row in samples:
            writer.writerow({k: row.get(k) for k in fieldnames})
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=dataset_{version_id}.csv"},
        )
    return Response(
        content=json.dumps(samples, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=dataset_{version_id}.json"},
    )
