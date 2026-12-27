from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    workspace_name: str | None = Field(default=None, min_length=2, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    is_active: bool
    is_superuser: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse
    default_workspace_id: str | None = None


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None


class WorkspaceResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: str | None
    owner_id: str
    created_at: datetime

    model_config = {"from_attributes": True}


class WorkspaceMemberCreate(BaseModel):
    email: EmailStr
    role: str = Field(default="member", pattern="^(owner|admin|member|reviewer|viewer)$")


class WorkspaceMemberResponse(BaseModel):
    id: str
    workspace_id: str
    user_id: str
    role: str
    email: str | None = None
    full_name: str | None = None


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = None
    environment: str = Field(default="development", max_length=40)


class ProjectResponse(BaseModel):
    id: str
    workspace_id: str
    name: str
    slug: str
    description: str | None
    environment: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    scopes: list[str] = Field(default_factory=lambda: ["eval:read", "eval:write"])


class ApiKeyCreatedResponse(BaseModel):
    id: str
    name: str
    key_prefix: str
    raw_key: str
    scopes: list[str]
    created_at: datetime


class ApiKeyResponse(BaseModel):
    id: str
    name: str
    key_prefix: str
    scopes: list[str]
    revoked_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class UserSettingsUpdate(BaseModel):
    theme: str | None = Field(default=None, pattern="^(dark|light|system)$")
    default_workspace_id: str | None = None
    preferences: dict[str, Any] | None = None


class UserSettingsResponse(BaseModel):
    theme: str
    default_workspace_id: str | None
    preferences: dict[str, Any]

    model_config = {"from_attributes": True}
