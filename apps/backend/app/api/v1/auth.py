from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, rate_limit_check, record_audit_log
from app.core.config import get_settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.session import get_db
from app.models.auth import Project, RefreshToken, User, UserSettings, Workspace, WorkspaceMember
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "workspace"
    return f"{base}-{uuid.uuid4().hex[:6]}"


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_check)],
)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    existing = await db.execute(select(User).where(User.email == payload.email.lower()))
    if existing.scalar_one_or_none() is not None:
        raise ConflictError("An account with this email already exists.")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        is_active=True,
        last_login_at=datetime.now(UTC),
    )
    db.add(user)
    await db.flush()

    ws_name = payload.workspace_name or f"{payload.full_name.split()[0]}'s Workspace"
    workspace = Workspace(
        name=ws_name,
        slug=_slugify(ws_name),
        description="Default workspace",
        owner_id=user.id,
    )
    db.add(workspace)
    await db.flush()

    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    db.add(
        Project(
            workspace_id=workspace.id,
            name="Default Project",
            slug=_slugify("default-project"),
            description="Starter AI evaluation project",
            environment="development",
            created_by=user.id,
        )
    )
    db.add(UserSettings(user_id=user.id, theme="dark", default_workspace_id=workspace.id))

    access_token = create_access_token(user.id)
    refresh_raw, refresh_exp = create_refresh_token(user.id)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_raw),
            expires_at=refresh_exp,
        )
    )

    await record_audit_log(
        db,
        action="user.registered",
        resource_type="user",
        resource_id=user.id,
        workspace_id=workspace.id,
        user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(user)

    settings = get_settings()
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_raw,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
        default_workspace_id=workspace.id,
    )


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit_check)])
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    res = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = res.scalar_one_or_none()
    if user is None or not user.password_hash or not verify_password(payload.password, user.password_hash):
        raise UnauthorizedError("Invalid email or password.")
    if not user.is_active:
        raise UnauthorizedError("Account is disabled.")

    user.last_login_at = datetime.now(UTC)
    access_token = create_access_token(user.id)
    refresh_raw, refresh_exp = create_refresh_token(user.id)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_raw),
            expires_at=refresh_exp,
        )
    )

    settings_res = await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    user_settings = settings_res.scalar_one_or_none()

    await record_audit_log(
        db,
        action="user.logged_in",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()

    settings = get_settings()
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_raw,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
        default_workspace_id=user_settings.default_workspace_id if user_settings else None,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(
    payload: RefreshRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    decoded = decode_token(payload.refresh_token, expected_type="refresh")
    user_id = decoded.get("sub")
    token_hash = hash_token(payload.refresh_token)

    res = await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    stored = res.scalar_one_or_none()
    if stored is None or stored.revoked_at is not None:
        raise UnauthorizedError("Refresh token is invalid or revoked.")

    user_res = await db.execute(select(User).where(User.id == user_id, User.is_active))
    user = user_res.scalar_one_or_none()
    if user is None:
        raise UnauthorizedError("User not found or inactive.")

    new_access = create_access_token(user.id)
    new_refresh_raw, new_refresh_exp = create_refresh_token(user.id)
    new_stored = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(new_refresh_raw),
        expires_at=new_refresh_exp,
    )
    db.add(new_stored)
    await db.flush()

    stored.revoked_at = datetime.now(UTC)
    stored.replaced_by_id = new_stored.id

    settings_res = await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    user_settings = settings_res.scalar_one_or_none()
    await db.commit()

    settings = get_settings()
    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh_raw,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
        default_workspace_id=user_settings.default_workspace_id if user_settings else None,
    )


@router.post("/logout")
async def logout(
    payload: LogoutRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    now = datetime.now(UTC)
    if payload.refresh_token:
        token_hash = hash_token(payload.refresh_token)
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == token_hash, RefreshToken.user_id == current_user.id)
            .values(revoked_at=now)
        )
    else:
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == current_user.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
    await db.commit()
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: Annotated[User, Depends(get_current_user)]) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    if not current_user.password_hash or not verify_password(
        payload.current_password, current_user.password_hash
    ):
        raise UnauthorizedError("Current password is incorrect.")

    current_user.password_hash = hash_password(payload.new_password)
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == current_user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await record_audit_log(
        db,
        action="user.password_changed",
        resource_type="user",
        resource_id=current_user.id,
        user_id=current_user.id,
    )
    await db.commit()
    return {"status": "password_updated"}


@router.get("/oauth/providers")
async def oauth_providers() -> dict[str, bool]:
    settings = get_settings()
    return {
        "google": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
        "github": bool(settings.GITHUB_CLIENT_ID and settings.GITHUB_CLIENT_SECRET),
    }


@router.post("/auto-session", response_model=TokenResponse)
async def auto_session(db: AsyncSession = Depends(get_db)) -> TokenResponse:
    """Return a session for the default local workspace operator without requiring login."""
    res = await db.execute(select(User).where(User.is_active).order_by(User.created_at.asc()).limit(1))
    user = res.scalar_one_or_none()
    workspace_id: str | None = None

    if user is None:
        user = User(
            email="operator@evalops.local",
            full_name="EvalOps Operator",
            password_hash=None,
            is_active=True,
            last_login_at=datetime.now(timezone.utc),
        )
        db.add(user)
        await db.flush()

        workspace = Workspace(
            name="AI EvalOps Workspace",
            slug=_slugify("ai-evalops"),
            description="Default local workspace",
            owner_id=user.id,
        )
        db.add(workspace)
        await db.flush()
        workspace_id = workspace.id

        db.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
        db.add(
            Project(
                workspace_id=workspace.id,
                name="Default Project",
                slug=_slugify("default-project"),
                description="Starter AI evaluation project",
                environment="development",
                created_by=user.id,
            )
        )
        db.add(UserSettings(user_id=user.id, theme="dark", default_workspace_id=workspace.id))
    else:
        s_res = await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
        us = s_res.scalar_one_or_none()
        if us and us.default_workspace_id:
            workspace_id = us.default_workspace_id
        else:
            m_res = await db.execute(
                select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == user.id).limit(1)
            )
            workspace_id = m_res.scalar_one_or_none()

    access_token = create_access_token(user.id)
    refresh_raw, refresh_exp = create_refresh_token(user.id)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_raw),
            expires_at=refresh_exp,
        )
    )
    await db.commit()
    await db.refresh(user)

    settings = get_settings()
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_raw,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
        default_workspace_id=workspace_id,
    )
