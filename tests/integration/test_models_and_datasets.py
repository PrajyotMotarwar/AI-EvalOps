from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.session import Base, get_db
from app.main import app
from evaluation_engine.schemas import MetricMeasurementType
from model_gateway import GatewayRequest, ModelProvider, UnifiedModelGateway


@pytest.fixture
async def client_and_auth():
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
                "email": "gw@evalops.dev",
                "full_name": "Gateway Tester",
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
async def test_gateway_deterministic_honest_telemetry() -> None:
    gw = UnifiedModelGateway()
    resp = await gw.generate(
        GatewayRequest(
            provider=ModelProvider.DETERMINISTIC_TEST,
            model_identifier="det-v1",
            messages=[{"role": "user", "content": "What is RAG faithfulness?"}],
        )
    )
    assert resp.model_identifier == "det-v1"
    assert "RAG faithfulness" in resp.content
    assert resp.token_measurement_type == MetricMeasurementType.ESTIMATED
    assert resp.cost_usd == 0.0


@pytest.mark.asyncio
async def test_credentials_models_and_datasets(client_and_auth) -> None:
    client, ws_id, proj_id, headers = client_and_auth

    # Encrypted credential never leaks plaintext api_key
    cred_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/credentials",
        headers=headers,
        json={"provider": "openai", "name": "dev-openai", "api_key": "sk-secret-test-999"},
    )
    assert cred_res.status_code == 201
    assert "sk-secret-test-999" not in cred_res.text
    cred_id = cred_res.json()["id"]

    # Register model
    mod_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/models",
        headers=headers,
        json={
            "provider": "ollama",
            "model_identifier": "llama3.1:8b",
            "display_name": "Llama 3.1 8B (Local)",
            "family": "llama",
            "is_local": True,
        },
    )
    assert mod_res.status_code == 201
    assert mod_res.json()["is_local"] is True
    assert cred_id

    # Upload CSV dataset
    csv_bytes = (
        b"input_question,expected_answer\n"
        b'"What is Qdrant?","A vector database."\n'
        b'"What is RAGAS?","A RAG evaluation framework."\n'
    )
    up_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=headers,
        data={"project_id": proj_id, "name": "RAG QA Set", "description": "Test CSV"},
        files={"file": ("rag_qa.csv", csv_bytes, "text/csv")},
    )
    assert up_res.status_code == 201
    ds_id = up_res.json()["dataset"]["id"]
    ver_id = up_res.json()["version"]["id"]
    assert up_res.json()["version"]["sample_count"] == 2

    # Filter samples
    filt = await client.get(
        f"/api/v1/workspaces/{ws_id}/datasets/{ds_id}/versions/{ver_id}/samples?q=Qdrant",
        headers=headers,
    )
    assert filt.status_code == 200
    assert len(filt.json()) == 1

    # Export CSV
    exp = await client.get(
        f"/api/v1/workspaces/{ws_id}/datasets/{ds_id}/versions/{ver_id}/export?format=csv",
        headers=headers,
    )
    assert exp.status_code == 200
    assert "What is Qdrant?" in exp.text
