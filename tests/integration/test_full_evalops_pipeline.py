from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.session import Base, get_db
from app.main import app


@pytest.fixture
async def e2e_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "ops@evalops.dev",
                "full_name": "Ops Lead",
                "password": "StrongPassword123!",
            },
        )
        data = reg.json()
        ws_id = data["default_workspace_id"]
        headers = {"Authorization": f"Bearer {data['access_token']}"}
        projs = await client.get(f"/api/v1/workspaces/{ws_id}/projects", headers=headers)
        proj_id = projs.json()[0]["id"]
        yield client, ws_id, proj_id, headers
    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_all_modules_pipelines_gates_and_reports(e2e_client) -> None:
    client, ws_id, proj_id, headers = e2e_client

    # 1. Knowledge Base + Document Upload + Hybrid Retrieval
    kb_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/knowledge-bases",
        headers=headers,
        json={"project_id": proj_id, "name": "Core Docs", "embedding_model": "nomic-embed-text"},
    )
    assert kb_res.status_code == 201
    kb_id = kb_res.json()["id"]

    doc_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/knowledge-bases/{kb_id}/documents",
        headers=headers,
        files={"file": ("arch.md", b"AI EvalOps uses PostgreSQL, Redis, and Qdrant.", "text/markdown")},
    )
    assert doc_res.status_code == 201
    assert doc_res.json()["chunk_count"] >= 1

    ret_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/knowledge-bases/{kb_id}/retrieve",
        headers=headers,
        json={"query": "PostgreSQL Qdrant", "mode": "hybrid", "top_k": 3},
    )
    assert ret_res.status_code == 200
    assert len(ret_res.json()["chunks"]) >= 1

    # 2. RAG Evaluation
    rag_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/evaluations/rag",
        headers=headers,
        json={
            "project_id": proj_id,
            "question": "What databases does AI EvalOps use?",
            "generated_answer": "AI EvalOps uses PostgreSQL, Redis, and Qdrant.",
            "retrieved_contexts": ["AI EvalOps uses PostgreSQL, Redis, and Qdrant."],
            "reference_answer": "PostgreSQL, Redis, and Qdrant.",
            "model_id": "llama3.1:8b",
        },
    )
    assert rag_res.status_code == 201
    rag_run_id = rag_res.json()["run_id"]

    # 3. Hallucination Detection
    hal_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/evaluations/hallucination",
        headers=headers,
        json={
            "project_id": proj_id,
            "response_text": "AI EvalOps uses PostgreSQL.",
            "source_passages": [{"passage": "AI EvalOps uses PostgreSQL."}],
            "model_id": "llama3.1:8b",
        },
    )
    assert hal_res.status_code == 201

    # 4. LLM Judge
    judge_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/evaluations/judge",
        headers=headers,
        json={
            "project_id": proj_id,
            "question": "What is RAG?",
            "response_a": "Retrieval-Augmented Generation combines retrieval with LLM generation.",
        },
    )
    assert judge_res.status_code == 201

    # 5. Prompt Creation, Test Case, and Execution
    pr_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/prompts",
        headers=headers,
        json={
            "project_id": proj_id,
            "name": "QA Prompt",
            "template_text": "Answer: {{ q }}",
        },
    )
    assert pr_res.status_code == 201
    prompt_id = pr_res.json()["id"]

    tc_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/prompts/{prompt_id}/test-cases",
        headers=headers,
        json={
            "name": "basic",
            "input_variables": {"q": "Qdrant"},
            "assertions": [{"type": "contains_all", "value": ["Qdrant"]}],
        },
    )
    assert tc_res.status_code == 201

    pr_run = await client.post(
        f"/api/v1/workspaces/{ws_id}/prompts/{prompt_id}/run",
        headers=headers,
        json={},
    )
    assert pr_run.status_code == 201
    assert pr_run.json()["output"]["overall_score"] == 1.0

    # 6. Unified Pipeline + Quality Gate + Human Review
    pipe_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/pipelines",
        headers=headers,
        json={
            "project_id": proj_id,
            "name": "Nightly Gate",
            "steps": [{"step_order": 1, "name": "rag_step", "module": "rag"}],
        },
    )
    assert pipe_res.status_code == 201
    pipe_id = pipe_res.json()["id"]

    trig = await client.post(
        f"/api/v1/workspaces/{ws_id}/pipelines/{pipe_id}/run", headers=headers
    )
    assert trig.status_code == 201
    assert trig.json()["status"] == "completed"

    gate_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/quality-gates",
        headers=headers,
        json={
            "project_id": proj_id,
            "name": "RAG Faithfulness Gate",
            "conditions": [{"metric_name": "faithfulness", "operator": ">=", "threshold": 0.5}],
        },
    )
    assert gate_res.status_code == 201
    gate_id = gate_res.json()["id"]

    gate_eval = await client.post(
        f"/api/v1/workspaces/{ws_id}/quality-gates/{gate_id}/evaluate/{rag_run_id}",
        headers=headers,
    )
    assert gate_eval.status_code == 200
    assert gate_eval.json()["overall_outcome"] == "pass"

    # 7. Analytics & Report Generation (PDF + XLSX)
    ov = await client.get(f"/api/v1/workspaces/{ws_id}/analytics/overview", headers=headers)
    assert ov.status_code == 200
    assert ov.json()["total_evaluations"] >= 5

    for fmt in ("pdf", "xlsx", "csv", "json"):
        rep = await client.post(
            f"/api/v1/workspaces/{ws_id}/reports/generate",
            headers=headers,
            json={"evaluation_run_id": rag_run_id, "title": "Test Report", "format": fmt},
        )
        assert rep.status_code == 201
        dl = await client.get(
            f"/api/v1/workspaces/{ws_id}/reports/{rep.json()['id']}/download",
            headers=headers,
        )
        assert dl.status_code == 200

    # 8. SSRF protection on webhook validation
    ssrf = await client.post(
        f"/api/v1/workspaces/{ws_id}/alerts/validate-webhook",
        headers=headers,
        json={"url": "http://127.0.0.1:8080/hook"},
    )
    assert ssrf.status_code == 422
