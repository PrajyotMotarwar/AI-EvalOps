from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_workspace_context, require_workspace_role
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.evaluations import EvaluationResult, EvaluationRun
from app.models.prompts_ops import Prompt, PromptTestCase, PromptTestRun, PromptVersion
from model_gateway import ModelProvider
from prompt_testing import (
    AssertionSpec,
    PromptTestCaseInput,
    PromptTestingInput,
    PromptTestRunner,
)
from prompt_testing.runner import extract_template_variables

router = APIRouter(prefix="/workspaces/{workspace_id}/prompts", tags=["Prompts & Testing"])


class PromptCreate(BaseModel):
    project_id: str
    name: str = Field(min_length=2, max_length=150)
    description: str | None = None
    template_text: str = Field(min_length=1)
    system_prompt: str | None = None
    change_description: str | None = "Initial version"


class PromptVersionCreate(BaseModel):
    template_text: str = Field(min_length=1)
    system_prompt: str | None = None
    change_description: str | None = None


class PromptTestCaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    input_variables: dict[str, Any] = Field(default_factory=dict)
    expected_answer: str | None = None
    assertions: list[AssertionSpec] = Field(default_factory=list)


class PromptRunRequest(BaseModel):
    prompt_version_id: str | None = None
    baseline_version_id: str | None = None
    provider: ModelProvider = ModelProvider.DETERMINISTIC_TEST
    model_identifier: str = "det-v1"
    regression_tolerance: float = 0.05


@router.get("")
async def list_prompts(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    project_id: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(Prompt).where(Prompt.workspace_id == ctx.workspace_id)
    if project_id:
        stmt = stmt.where(Prompt.project_id == project_id)
    res = await db.execute(stmt.order_by(Prompt.created_at.desc()))
    return [
        {
            "id": p.id,
            "project_id": p.project_id,
            "name": p.name,
            "description": p.description,
            "active_version_id": p.active_version_id,
            "created_at": p.created_at,
        }
        for p in res.scalars().all()
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_prompt(
    payload: PromptCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    prompt = Prompt(
        workspace_id=ctx.workspace_id,
        project_id=payload.project_id,
        name=payload.name,
        description=payload.description,
    )
    db.add(prompt)
    await db.flush()

    variables = extract_template_variables(payload.template_text)
    version = PromptVersion(
        prompt_id=prompt.id,
        version_number=1,
        template_text=payload.template_text,
        system_prompt=payload.system_prompt,
        variables=variables,
        change_description=payload.change_description,
        created_by=ctx.user.id,
    )
    db.add(version)
    await db.flush()
    prompt.active_version_id = version.id
    await db.commit()
    return {
        "id": prompt.id,
        "name": prompt.name,
        "active_version_id": version.id,
        "version_number": 1,
        "variables": variables,
    }


@router.get("/{prompt_id}/versions")
async def list_prompt_versions(
    prompt_id: str,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    p_res = await db.execute(
        select(Prompt).where(Prompt.id == prompt_id, Prompt.workspace_id == ctx.workspace_id)
    )
    if p_res.scalar_one_or_none() is None:
        raise NotFoundError("Prompt", prompt_id)
    res = await db.execute(
        select(PromptVersion)
        .where(PromptVersion.prompt_id == prompt_id)
        .order_by(PromptVersion.version_number.desc())
    )
    return [
        {
            "id": v.id,
            "version_number": v.version_number,
            "template_text": v.template_text,
            "system_prompt": v.system_prompt,
            "variables": v.variables,
            "change_description": v.change_description,
            "created_at": v.created_at,
        }
        for v in res.scalars().all()
    ]


@router.post("/{prompt_id}/versions", status_code=status.HTTP_201_CREATED)
async def create_prompt_version(
    prompt_id: str,
    payload: PromptVersionCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    p_res = await db.execute(
        select(Prompt).where(Prompt.id == prompt_id, Prompt.workspace_id == ctx.workspace_id)
    )
    prompt = p_res.scalar_one_or_none()
    if prompt is None:
        raise NotFoundError("Prompt", prompt_id)

    max_v = await db.execute(
        select(func.coalesce(func.max(PromptVersion.version_number), 0)).where(
            PromptVersion.prompt_id == prompt_id
        )
    )
    next_v = int(max_v.scalar_one()) + 1
    variables = extract_template_variables(payload.template_text)
    version = PromptVersion(
        prompt_id=prompt_id,
        version_number=next_v,
        template_text=payload.template_text,
        system_prompt=payload.system_prompt,
        variables=variables,
        change_description=payload.change_description,
        created_by=ctx.user.id,
    )
    db.add(version)
    await db.flush()
    prompt.active_version_id = version.id
    await db.commit()
    return {
        "id": version.id,
        "version_number": version.version_number,
        "variables": variables,
    }


@router.get("/{prompt_id}/test-cases")
async def list_test_cases(
    prompt_id: str,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    p_res = await db.execute(
        select(Prompt).where(Prompt.id == prompt_id, Prompt.workspace_id == ctx.workspace_id)
    )
    if p_res.scalar_one_or_none() is None:
        raise NotFoundError("Prompt", prompt_id)
    res = await db.execute(
        select(PromptTestCase).where(PromptTestCase.prompt_id == prompt_id)
    )
    return [
        {
            "id": tc.id,
            "name": tc.name,
            "input_variables": tc.input_variables,
            "expected_answer": tc.expected_answer,
            "assertions": tc.assertions,
        }
        for tc in res.scalars().all()
    ]


@router.post("/{prompt_id}/test-cases", status_code=status.HTTP_201_CREATED)
async def create_test_case(
    prompt_id: str,
    payload: PromptTestCaseCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    p_res = await db.execute(
        select(Prompt).where(Prompt.id == prompt_id, Prompt.workspace_id == ctx.workspace_id)
    )
    if p_res.scalar_one_or_none() is None:
        raise NotFoundError("Prompt", prompt_id)
    tc = PromptTestCase(
        prompt_id=prompt_id,
        name=payload.name,
        input_variables=payload.input_variables,
        expected_answer=payload.expected_answer,
        assertions=[a.model_dump() for a in payload.assertions],
    )
    db.add(tc)
    await db.commit()
    await db.refresh(tc)
    return {"id": tc.id, "name": tc.name}


@router.post("/{prompt_id}/run", status_code=status.HTTP_201_CREATED)
async def run_prompt_tests(
    prompt_id: str,
    payload: PromptRunRequest,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    p_res = await db.execute(
        select(Prompt).where(Prompt.id == prompt_id, Prompt.workspace_id == ctx.workspace_id)
    )
    prompt = p_res.scalar_one_or_none()
    if prompt is None:
        raise NotFoundError("Prompt", prompt_id)

    ver_id = payload.prompt_version_id or prompt.active_version_id
    v_res = await db.execute(select(PromptVersion).where(PromptVersion.id == ver_id))
    version = v_res.scalar_one_or_none()
    if version is None:
        raise NotFoundError("PromptVersion", ver_id)

    tc_res = await db.execute(
        select(PromptTestCase).where(PromptTestCase.prompt_id == prompt_id)
    )
    test_cases = tc_res.scalars().all()

    baseline_pass_rate: float | None = None
    if payload.baseline_version_id:
        b_res = await db.execute(
            select(PromptTestRun)
            .where(PromptTestRun.prompt_version_id == payload.baseline_version_id)
            .order_by(PromptTestRun.created_at.desc())
            .limit(1)
        )
        base_run = b_res.scalar_one_or_none()
        if base_run:
            baseline_pass_rate = base_run.pass_rate

    runner = PromptTestRunner()
    now = datetime.now(UTC)
    out = await runner.evaluate(
        PromptTestingInput(
            template_text=version.template_text,
            system_prompt=version.system_prompt,
            provider=payload.provider,
            model_identifier=payload.model_identifier,
            test_cases=[
                PromptTestCaseInput(
                    name=tc.name,
                    variables=tc.input_variables,
                    assertions=[AssertionSpec(**a) for a in tc.assertions],
                )
                for tc in test_cases
            ],
            baseline_pass_rate=baseline_pass_rate,
            regression_tolerance=payload.regression_tolerance,
        )
    )

    run = EvaluationRun(
        workspace_id=ctx.workspace_id,
        project_id=prompt.project_id,
        module="prompt",
        status="completed",
        model_id=payload.model_identifier,
        overall_score=out.overall_score,
        total_cases=len(test_cases),
        completed_cases=len(test_cases),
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
            )
        )

    reg = out.artifacts["regression"]
    ptr = PromptTestRun(
        workspace_id=ctx.workspace_id,
        evaluation_run_id=run.id,
        prompt_version_id=version.id,
        baseline_version_id=payload.baseline_version_id,
        pass_rate=out.overall_score or 0.0,
        regression_detected=reg["regression_detected"],
        regression_summary=reg,
        case_results=out.artifacts["case_results"],
    )
    db.add(ptr)
    await db.commit()
    return {"run_id": run.id, "prompt_test_run_id": ptr.id, "output": out.model_dump()}
