from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_token, hash_token
from app.db.session import get_db
from app.models.auth import ApiKey, User, WorkspaceMember
from app.models.prompts_ops import AuditLog

bearer_scheme = HTTPBearer(auto_error=False)

# In-memory sliding-window rate limiter fallback when Redis is unavailable
_rate_buckets: dict[str, list[float]] = defaultdict(list)


async def rate_limit_check(
    request: Request,
    max_requests: int = 120,
    window_seconds: int = 60,
) -> None:
    client_ip = request.client.host if request.client else "unknown"
    key = f"{client_ip}:{request.url.path}"
    now = time.monotonic()
    bucket = [t for t in _rate_buckets[key] if now - t < window_seconds]
    if len(bucket) >= max_requests:
        raise ForbiddenError("Rate limit exceeded. Please retry later.")
    bucket.append(now)
    _rate_buckets[key] = bucket


@dataclass
class AuthPrincipal:
    user: User
    api_key: ApiKey | None = None


async def get_current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    db: AsyncSession = Depends(get_db),
) -> AuthPrincipal:
    if x_api_key:
        key_hash = hash_token(x_api_key)
        res = await db.execute(
            select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.revoked_at.is_(None))
        )
        api_key = res.scalar_one_or_none()
        if api_key is None:
            raise UnauthorizedError("Invalid or revoked API key.")
        user_res = await db.execute(select(User).where(User.id == api_key.user_id, User.is_active))
        user = user_res.scalar_one_or_none()
        if user is None:
            raise UnauthorizedError("API key owner is inactive.")
        return AuthPrincipal(user=user, api_key=api_key)

    if not credentials or not credentials.credentials:
        raise UnauthorizedError("Missing bearer token or X-API-Key header.")

    payload = decode_token(credentials.credentials, expected_type="access")
    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedError("Invalid token subject.")

    res = await db.execute(select(User).where(User.id == user_id, User.is_active))
    user = res.scalar_one_or_none()
    if user is None:
        raise UnauthorizedError("User not found or inactive.")
    return AuthPrincipal(user=user)


async def get_current_user(
    principal: Annotated[AuthPrincipal, Depends(get_current_principal)],
) -> User:
    return principal.user


@dataclass
class WorkspaceContext:
    workspace_id: str
    user: User
    role: str
    api_key: ApiKey | None = None


async def get_workspace_context(
    workspace_id: str,
    principal: Annotated[AuthPrincipal, Depends(get_current_principal)],
    db: AsyncSession = Depends(get_db),
) -> WorkspaceContext:
    if principal.api_key and principal.api_key.workspace_id != workspace_id:
        raise ForbiddenError("API key is not scoped to this workspace.")

    res = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == principal.user.id,
        )
    )
    membership = res.scalar_one_or_none()
    if membership is None and not principal.user.is_superuser:
        raise ForbiddenError("Access denied: you are not a member of this workspace.")

    role = membership.role if membership else "owner"
    return WorkspaceContext(
        workspace_id=workspace_id,
        user=principal.user,
        role=role,
        api_key=principal.api_key,
    )


def require_workspace_role(*allowed_roles: str):
    async def _checker(
        ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    ) -> WorkspaceContext:
        if ctx.role not in allowed_roles and not ctx.user.is_superuser:
            raise ForbiddenError(f"Requires one of roles: {', '.join(allowed_roles)}")
        return ctx

    return _checker


async def record_audit_log(
    db: AsyncSession,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    workspace_id: str | None = None,
    user_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    log = AuditLog(
        workspace_id=workspace_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        details=details or {},
    )
    db.add(log)
