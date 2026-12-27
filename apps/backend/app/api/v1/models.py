from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WorkspaceContext,
    get_workspace_context,
    record_audit_log,
    require_workspace_role,
)
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ExternalServiceError, NotFoundError
from app.core.security import decrypt_secret, encrypt_secret
from app.db.session import get_db
from app.models.models_registry import AIModel, ProviderCredential
from app.schemas.models_datasets import (
    AIModelCreate,
    AIModelResponse,
    CredentialCreate,
    CredentialResponse,
    ModelConnectionTestRequest,
)
from model_gateway import ModelProvider, UnifiedModelGateway

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["Models & Credentials"])
_gateway = UnifiedModelGateway()


@router.get("/credentials", response_model=list[CredentialResponse])
async def list_credentials(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[CredentialResponse]:
    res = await db.execute(
        select(ProviderCredential)
        .where(ProviderCredential.workspace_id == ctx.workspace_id)
        .order_by(ProviderCredential.created_at.desc())
    )
    return [CredentialResponse.model_validate(c) for c in res.scalars().all()]


@router.post("/credentials", response_model=CredentialResponse, status_code=status.HTTP_201_CREATED)
async def create_credential(
    payload: CredentialCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> CredentialResponse:
    existing = await db.execute(
        select(ProviderCredential).where(
            ProviderCredential.workspace_id == ctx.workspace_id,
            ProviderCredential.name == payload.name,
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise ConflictError("A credential with this name already exists in this workspace.")

    cred = ProviderCredential(
        workspace_id=ctx.workspace_id,
        provider=payload.provider.lower(),
        name=payload.name,
        encrypted_api_key=encrypt_secret(payload.api_key),
        base_url=payload.base_url,
        created_by=ctx.user.id,
    )
    db.add(cred)
    await record_audit_log(
        db,
        action="credential.created",
        resource_type="provider_credential",
        resource_id=cred.id,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
    )
    await db.commit()
    await db.refresh(cred)
    return CredentialResponse.model_validate(cred)


@router.delete("/credentials/{credential_id}")
async def delete_credential(
    credential_id: str,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    res = await db.execute(
        select(ProviderCredential).where(
            ProviderCredential.id == credential_id,
            ProviderCredential.workspace_id == ctx.workspace_id,
        )
    )
    cred = res.scalar_one_or_none()
    if cred is None:
        raise NotFoundError("ProviderCredential", credential_id)
    await db.delete(cred)
    await db.commit()
    return {"status": "deleted"}


@router.get("/models", response_model=list[AIModelResponse])
async def list_models(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[AIModelResponse]:
    res = await db.execute(
        select(AIModel)
        .where(AIModel.workspace_id == ctx.workspace_id)
        .order_by(AIModel.created_at.desc())
    )
    return [AIModelResponse.model_validate(m) for m in res.scalars().all()]


@router.post("/models", response_model=AIModelResponse, status_code=status.HTTP_201_CREATED)
async def register_model(
    payload: AIModelCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> AIModelResponse:
    existing = await db.execute(
        select(AIModel).where(
            AIModel.workspace_id == ctx.workspace_id,
            AIModel.provider == payload.provider.lower(),
            AIModel.model_identifier == payload.model_identifier,
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise ConflictError("This model is already registered in the workspace.")

    model = AIModel(
        workspace_id=ctx.workspace_id,
        provider=payload.provider.lower(),
        model_identifier=payload.model_identifier,
        display_name=payload.display_name,
        family=payload.family,
        credential_id=payload.credential_id,
        base_url=payload.base_url,
        context_window=payload.context_window,
        supports_streaming=payload.supports_streaming,
        supports_json_mode=payload.supports_json_mode,
        input_cost_per_1k=payload.input_cost_per_1k,
        output_cost_per_1k=payload.output_cost_per_1k,
        is_local=payload.is_local or payload.provider.lower() == "ollama",
    )
    db.add(model)
    await record_audit_log(
        db,
        action="model.registered",
        resource_type="ai_model",
        resource_id=model.id,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
    )
    await db.commit()
    await db.refresh(model)
    return AIModelResponse.model_validate(model)


@router.delete("/models/{model_id}")
async def delete_model(
    model_id: str,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    res = await db.execute(
        select(AIModel).where(AIModel.id == model_id, AIModel.workspace_id == ctx.workspace_id)
    )
    model = res.scalar_one_or_none()
    if model is None:
        raise NotFoundError("AIModel", model_id)
    await db.delete(model)
    await db.commit()
    return {"status": "deleted"}


@router.get("/models/discover/ollama")
async def discover_ollama(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
) -> dict[str, Any]:
    settings = get_settings()
    try:
        models = await _gateway.discover_ollama_models(settings.OLLAMA_BASE_URL)
        return {"base_url": settings.OLLAMA_BASE_URL, "models": models}
    except Exception as exc:
        raise ExternalServiceError("Ollama", str(exc)) from exc


@router.post("/models/test-connection")
async def test_model_connection(
    payload: ModelConnectionTestRequest,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    api_key: str | None = None
    base_url = payload.base_url
    if payload.credential_id:
        res = await db.execute(
            select(ProviderCredential).where(
                ProviderCredential.id == payload.credential_id,
                ProviderCredential.workspace_id == ctx.workspace_id,
            )
        )
        cred = res.scalar_one_or_none()
        if cred is None:
            raise NotFoundError("ProviderCredential", payload.credential_id)
        api_key = decrypt_secret(cred.encrypted_api_key)
        base_url = base_url or cred.base_url

    try:
        provider_enum = ModelProvider(payload.provider.lower())
        return await _gateway.test_connection(
            provider=provider_enum,
            model_identifier=payload.model_identifier,
            api_key=api_key,
            base_url=base_url,
        )
    except Exception as exc:
        raise ExternalServiceError(payload.provider, str(exc)) from exc
