from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.datasets import router as datasets_router
from app.api.v1.evaluations import router as evaluations_router
from app.api.v1.health import router as health_router
from app.api.v1.knowledge_bases import router as kb_router
from app.api.v1.models import router as models_router
from app.api.v1.pipelines_ops import router as ops_router
from app.api.v1.prompts import router as prompts_router
from app.api.v1.workspaces import router as workspaces_router
from app.api.v1.ws import router as ws_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(workspaces_router)
api_router.include_router(models_router)
api_router.include_router(datasets_router)
api_router.include_router(kb_router)
api_router.include_router(evaluations_router)
api_router.include_router(prompts_router)
api_router.include_router(ops_router)
api_router.include_router(ws_router)
