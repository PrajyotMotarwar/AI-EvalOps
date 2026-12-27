from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.db.session import AsyncSessionLocal
from app.models.evaluations import EvaluationRun

router = APIRouter(tags=["WebSocket Monitor"])


@router.websocket("/ws/evaluations/{run_id}")
async def evaluation_progress_ws(websocket: WebSocket, run_id: str) -> None:
    await websocket.accept()
    try:
        while True:
            async with AsyncSessionLocal() as db:
                res = await db.execute(select(EvaluationRun).where(EvaluationRun.id == run_id))
                run = res.scalar_one_or_none()
                if run is None:
                    await websocket.send_json({"error": "EvaluationRun not found", "run_id": run_id})
                    break
                await websocket.send_json(
                    {
                        "run_id": run.id,
                        "status": run.status,
                        "total_cases": run.total_cases,
                        "completed_cases": run.completed_cases,
                        "failed_cases": run.failed_cases,
                        "overall_score": run.overall_score,
                    }
                )
                if run.status in {"completed", "failed", "cancelled"}:
                    break
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        return
