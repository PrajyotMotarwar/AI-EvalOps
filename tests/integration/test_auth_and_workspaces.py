from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.session import Base, get_db
from app.main import app


@pytest.fixture
async def test_client():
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
        yield client
    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_auth_lifecycle_and_workspace_isolation(test_client: AsyncClient) -> None:
    # 1. Register user A
    reg_a = await test_client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@evalops.dev",
            "full_name": "Alice Engineer",
            "password": "StrongPassword123!",
            "workspace_name": "Alice Lab",
        },
    )
    assert reg_a.status_code == 201
    data_a = reg_a.json()
    ws_a = data_a["default_workspace_id"]
    token_a = data_a["access_token"]
    refresh_a = data_a["refresh_token"]

    # 2. Me endpoint
    me_res = await test_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token_a}"}
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "alice@evalops.dev"

    # 3. Refresh token rotation
    ref_res = await test_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_a}
    )
    assert ref_res.status_code == 200
    new_token_a = ref_res.json()["access_token"]

    # Old refresh token must be rejected
    ref_old = await test_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_a}
    )
    assert ref_old.status_code == 401

    # 4. Register user B and verify workspace isolation
    reg_b = await test_client.post(
        "/api/v1/auth/register",
        json={
            "email": "bob@evalops.dev",
            "full_name": "Bob Reviewer",
            "password": "StrongPassword456!",
        },
    )
    assert reg_b.status_code == 201
    token_b = reg_b.json()["access_token"]

    cross_ws = await test_client.get(
        f"/api/v1/workspaces/{ws_a}/projects",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert cross_ws.status_code == 403

    # 5. API key creation and usage
    key_res = await test_client.post(
        f"/api/v1/workspaces/{ws_a}/api-keys",
        headers={"Authorization": f"Bearer {new_token_a}"},
        json={"name": "CI Key", "scopes": ["eval:read"]},
    )
    assert key_res.status_code == 201
    raw_key = key_res.json()["raw_key"]
    key_id = key_res.json()["id"]

    proj_via_key = await test_client.get(
        f"/api/v1/workspaces/{ws_a}/projects", headers={"X-API-Key": raw_key}
    )
    assert proj_via_key.status_code == 200
    assert len(proj_via_key.json()) == 1

    # Revoke key
    rev_res = await test_client.delete(
        f"/api/v1/workspaces/{ws_a}/api-keys/{key_id}",
        headers={"Authorization": f"Bearer {new_token_a}"},
    )
    assert rev_res.status_code == 200

    proj_revoked = await test_client.get(
        f"/api/v1/workspaces/{ws_a}/projects", headers={"X-API-Key": raw_key}
    )
    assert proj_revoked.status_code == 401
