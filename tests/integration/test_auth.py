from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import add_user, login


async def test_login_and_me(client: AsyncClient, db_session: AsyncSession) -> None:
    await add_user(
        db_session,
        email="operator@example.com",
        password="correct-horse",
        roles=["operator"],
    )
    headers = await login(client, "operator@example.com", "correct-horse")
    me = await client.get("/v1/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["data"]["email"] == "operator@example.com"
    assert "password_hash" not in me.json()["data"]

    missing = await client.post(
        "/v1/auth/login",
        json={"email": "missing@example.com", "password": "correct-horse"},
    )
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "UNAUTHORIZED"


async def test_admin_requires_operator(client: AsyncClient, db_session: AsyncSession) -> None:
    anonymous = await client.get("/v1/admin/events")
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "UNAUTHORIZED"

    await add_user(
        db_session,
        email="member@example.com",
        password="member-password",
        roles=["member"],
    )
    headers = await login(client, "member@example.com", "member-password")
    forbidden = await client.get("/v1/admin/events", headers=headers)
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"
