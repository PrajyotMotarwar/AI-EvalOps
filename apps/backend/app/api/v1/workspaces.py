from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WorkspaceContext,
    get_current_user,
    get_workspace_context,
    record_audit_log,
    require_workspace_role,
)
from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import generate_api_key
from app.db.session import get_db
from app.models.auth import ApiKey, Project, User, UserSettings, Workspace, WorkspaceMember
from app.schemas.auth import (
    ApiKeyCreate,
    ApiKeyCreatedResponse,
    ApiKeyResponse,
    ProjectCreate,
    ProjectResponse,
    UserSettingsResponse,
    UserSettingsUpdate,
    WorkspaceCreate,
    WorkspaceMemberCreate,
    WorkspaceMemberResponse,
    WorkspaceResponse,
)

router = APIRouter(tags=["Workspaces & Projects"])


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "item"
    return f"{base}-{uuid.uuid4().hex[:6]}"


@router.get("/workspaces", response_model=list[WorkspaceResponse])
async def list_workspaces(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceResponse]:
    res = await db.execute(
        select(Workspace)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == current_user.id)
        .order_by(Workspace.created_at.desc())
    )
    return [WorkspaceResponse.model_validate(w) for w in res.scalars().all()]


@router.post("/workspaces", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    ws = Workspace(
        name=payload.name,
        slug=_slugify(payload.name),
        description=payload.description,
        owner_id=current_user.id,
    )
    db.add(ws)
    await db.flush()
    db.add(WorkspaceMember(workspace_id=ws.id, user_id=current_user.id, role="owner"))
    await record_audit_log(
        db,
        action="workspace.created",
        resource_type="workspace",
        resource_id=ws.id,
        workspace_id=ws.id,
        user_id=current_user.id,
    )
    await db.commit()
    await db.refresh(ws)
    return WorkspaceResponse.model_validate(ws)


@router.get("/workspaces/{workspace_id}/members", response_model=list[WorkspaceMemberResponse])
async def list_members(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceMemberResponse]:
    res = await db.execute(
        select(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .where(WorkspaceMember.workspace_id == ctx.workspace_id)
    )
    return [
        WorkspaceMemberResponse(
            id=m.id,
            workspace_id=m.workspace_id,
            user_id=m.user_id,
            role=m.role,
            email=u.email,
            full_name=u.full_name,
        )
        for m, u in res.all()
    ]


@router.post(
    "/workspaces/{workspace_id}/members",
    response_model=WorkspaceMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_member(
    payload: WorkspaceMemberCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin"))],
    db: AsyncSession = Depends(get_db),
) -> WorkspaceMemberResponse:
    user_res = await db.execute(select(User).where(User.email == payload.email.lower()))
    target_user = user_res.scalar_one_or_none()
    if target_user is None:
        raise NotFoundError("User", payload.email)

    existing = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ctx.workspace_id,
            WorkspaceMember.user_id == target_user.id,
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise ConflictError("User is already a member of this workspace.")

    member = WorkspaceMember(
        workspace_id=ctx.workspace_id,
        user_id=target_user.id,
        role=payload.role,
    )
    db.add(member)
    await record_audit_log(
        db,
        action="workspace.member_added",
        resource_type="workspace_member",
        resource_id=target_user.id,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        details={"role": payload.role},
    )
    await db.commit()
    await db.refresh(member)
    return WorkspaceMemberResponse(
        id=member.id,
        workspace_id=member.workspace_id,
        user_id=member.user_id,
        role=member.role,
        email=target_user.email,
        full_name=target_user.full_name,
    )


@router.get("/workspaces/{workspace_id}/projects", response_model=list[ProjectResponse])
async def list_projects(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[ProjectResponse]:
    res = await db.execute(
        select(Project)
        .where(Project.workspace_id == ctx.workspace_id)
        .order_by(Project.created_at.desc())
    )
    return [ProjectResponse.model_validate(p) for p in res.scalars().all()]


@router.post(
    "/workspaces/{workspace_id}/projects",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_project(
    payload: ProjectCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    project = Project(
        workspace_id=ctx.workspace_id,
        name=payload.name,
        slug=_slugify(payload.name),
        description=payload.description,
        environment=payload.environment,
        created_by=ctx.user.id,
    )
    db.add(project)
    await record_audit_log(
        db,
        action="project.created",
        resource_type="project",
        resource_id=project.id,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
    )
    await db.commit()
    await db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.get("/workspaces/{workspace_id}/api-keys", response_model=list[ApiKeyResponse])
async def list_api_keys(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[ApiKeyResponse]:
    res = await db.execute(
        select(ApiKey)
        .where(ApiKey.workspace_id == ctx.workspace_id)
        .order_by(ApiKey.created_at.desc())
    )
    return [ApiKeyResponse.model_validate(k) for k in res.scalars().all()]


@router.post(
    "/workspaces/{workspace_id}/api-keys",
    response_model=ApiKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_api_key(
    payload: ApiKeyCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> ApiKeyCreatedResponse:
    raw_key, key_prefix, key_hash = generate_api_key()
    api_key = ApiKey(
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        name=payload.name,
        key_prefix=key_prefix,
        key_hash=key_hash,
        scopes=payload.scopes,
    )
    db.add(api_key)
    await record_audit_log(
        db,
        action="api_key.created",
        resource_type="api_key",
        resource_id=api_key.id,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
    )
    await db.commit()
    await db.refresh(api_key)
    return ApiKeyCreatedResponse(
        id=api_key.id,
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        raw_key=raw_key,
        scopes=api_key.scopes,
        created_at=api_key.created_at,
    )


@router.delete("/workspaces/{workspace_id}/api-keys/{key_id}")
async def revoke_api_key(
    key_id: str,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    res = await db.execute(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.workspace_id == ctx.workspace_id)
    )
    api_key = res.scalar_one_or_none()
    if api_key is None:
        raise NotFoundError("ApiKey", key_id)
    api_key.revoked_at = datetime.now(UTC)
    await record_audit_log(
        db,
        action="api_key.revoked",
        resource_type="api_key",
        resource_id=key_id,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
    )
    await db.commit()
    return {"status": "revoked"}


@router.get("/settings", response_model=UserSettingsResponse)
async def get_user_settings(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> UserSettingsResponse:
    res = await db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id))
    settings_obj = res.scalar_one_or_none()
    if settings_obj is None:
        settings_obj = UserSettings(user_id=current_user.id, theme="dark")
        db.add(settings_obj)
        await db.commit()
        await db.refresh(settings_obj)
    return UserSettingsResponse.model_validate(settings_obj)


@router.patch("/settings", response_model=UserSettingsResponse)
async def update_user_settings(
    payload: UserSettingsUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> UserSettingsResponse:
    res = await db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id))
    settings_obj = res.scalar_one_or_none()
    if settings_obj is None:
        settings_obj = UserSettings(user_id=current_user.id, theme="dark")
        db.add(settings_obj)
    if payload.theme is not None:
        settings_obj.theme = payload.theme
    if payload.default_workspace_id is not None:
        settings_obj.default_workspace_id = payload.default_workspace_id
    if payload.preferences is not None:
        settings_obj.preferences = payload.preferences
    await db.commit()
    await db.refresh(settings_obj)
    return UserSettingsResponse.model_validate(settings_obj)
