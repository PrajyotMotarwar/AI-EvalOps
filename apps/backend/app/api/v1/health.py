from __future__ import annotations

from fastapi import APIRouter

from app.db.redis import check_redis_health
from app.db.session import check_db_health
from app.db.vector_store import check_vector_health

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "ai-evalops-backend"}


@router.get("/ready")
async def readiness_check() -> dict[str, object]:
    db_ok = await check_db_health()
    redis_ok = await check_redis_health()
    vector_info = check_vector_health()
    overall = "ready" if db_ok else "degraded"
    return {
        "status": overall,
        "checks": {
            "database": "ok" if db_ok else "unavailable",
            "redis": "ok" if redis_ok else "unavailable",
            "upstash_vector": vector_info,
        },
    }
