import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import add_user, login
from wellness_api.modules.identity.roles import PUBLISH, Role, has_privilege
from wellness_api.modules.identity.service import (
    authenticate,
    create_account,
    upsert_admin,
    upsert_operator,
)
from wellness_api.shared.errors import UnauthorizedError, ValidationDomainError


def test_unknown_role_grants_nothing() -> None:
    assert has_privilege(["not-a-role"], PUBLISH) is False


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


async def test_admin_can_publish_and_create_operator(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await add_user(
        db_session,
        email="admin@example.com",
        password="admin-password",
        roles=["admin"],
    )
    headers = await login(client, "admin@example.com", "admin-password")
    publishing = await client.get("/v1/admin/events", headers=headers)
    assert publishing.status_code == 200

    created = await client.post(
        "/v1/admin/create-account",
        headers=headers,
        json={
            "email": "ops@example.com",
            "password": "operator-password",
            "name": "Ops",
            "role": "operator",
        },
    )
    assert created.status_code == 201
    body = created.json()["data"]
    assert body["email"] == "ops@example.com"
    assert body["name"] == "Ops"
    assert body["roles"] == ["operator"]
    assert "password_hash" not in body

    operator_headers = await login(client, "ops@example.com", "operator-password")
    operator_publishing = await client.get("/v1/admin/events", headers=operator_headers)
    assert operator_publishing.status_code == 200
    operator_create = await client.post(
        "/v1/admin/create-account",
        headers=operator_headers,
        json={
            "email": "other@example.com",
            "password": "operator-password",
            "role": "operator",
        },
    )
    assert operator_create.status_code == 403
    assert operator_create.json()["error"]["code"] == "FORBIDDEN"


async def test_create_account_requires_admin(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    anonymous = await client.post(
        "/v1/admin/create-account",
        json={
            "email": "ops@example.com",
            "password": "operator-password",
            "role": "operator",
        },
    )
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "UNAUTHORIZED"

    await add_user(
        db_session,
        email="member@example.com",
        password="member-password",
        roles=["member"],
    )
    headers = await login(client, "member@example.com", "member-password")
    forbidden = await client.post(
        "/v1/admin/create-account",
        headers=headers,
        json={
            "email": "ops@example.com",
            "password": "operator-password",
            "role": "operator",
        },
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"


async def test_create_account_rejects_duplicate_and_unassignable_role(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await add_user(
        db_session,
        email="admin@example.com",
        password="admin-password",
        roles=["admin"],
    )
    headers = await login(client, "admin@example.com", "admin-password")
    payload = {
        "email": "ops@example.com",
        "password": "operator-password",
        "role": "operator",
    }
    created = await client.post("/v1/admin/create-account", headers=headers, json=payload)
    assert created.status_code == 201

    duplicate = await client.post("/v1/admin/create-account", headers=headers, json=payload)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CONFLICT"

    unassignable = await client.post(
        "/v1/admin/create-account",
        headers=headers,
        json={**payload, "email": "admin2@example.com", "role": "admin"},
    )
    assert unassignable.status_code == 422
    assert unassignable.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_create_account_service_rejects_unassignable_role(
    db_session: AsyncSession,
) -> None:
    with pytest.raises(ValidationDomainError):
        await create_account(
            db_session,
            email="admin2@example.com",
            password="admin-password",
            name=None,
            role=Role.ADMIN,
        )


async def test_create_account_normalizes_email(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await add_user(
        db_session,
        email="admin@example.com",
        password="admin-password",
        roles=["admin"],
    )
    headers = await login(client, "admin@example.com", "admin-password")
    created = await client.post(
        "/v1/admin/create-account",
        headers=headers,
        json={
            "email": "  Ops@Example.com ",
            "password": "operator-password",
            "role": "operator",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["data"]["email"] == "ops@example.com"

    signed_in = await login(client, "OPS@example.com", "operator-password")
    me = await client.get("/v1/me", headers=signed_in)
    assert me.status_code == 200
    assert me.json()["data"]["email"] == "ops@example.com"

    duplicate = await client.post(
        "/v1/admin/create-account",
        headers=headers,
        json={
            "email": "ops@example.com",
            "password": "operator-password",
            "role": "operator",
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CONFLICT"


async def test_null_password_hash_cannot_authenticate(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = await add_user(
        db_session,
        email="nopass@example.com",
        password="member-password",
        roles=["member"],
    )
    user.password_hash = None
    await db_session.commit()
    monkeypatch.setattr(
        "wellness_api.modules.identity.service.verify_password",
        lambda _password, _password_hash: True,
    )

    with pytest.raises(UnauthorizedError):
        await authenticate(db_session, "nopass@example.com", "anything")


async def test_upsert_operator_keeps_existing_roles(db_session: AsyncSession) -> None:
    admin = await upsert_admin(
        db_session,
        email="both@example.com",
        password="admin-password",
        name="Ada",
    )
    updated = await upsert_operator(
        db_session,
        email="  Both@Example.com ",
        password="operator-password",
        name=None,
    )
    assert updated.id == admin.id
    assert updated.roles == ["admin", "operator"]
    assert updated.name == "Ada"


async def test_upsert_admin_replaces_roles(db_session: AsyncSession) -> None:
    operator = await upsert_operator(
        db_session,
        email="ops@example.com",
        password="operator-password",
        name="Ops",
    )
    assert operator.roles == ["operator"]

    admin = await upsert_admin(
        db_session,
        email="ops@example.com",
        password="admin-password",
        name="Ada",
    )
    assert admin.id == operator.id
    assert admin.roles == ["admin"]
    assert admin.name == "Ada"

    created = await upsert_admin(
        db_session,
        email="new-admin@example.com",
        password="admin-password",
        name=None,
    )
    assert created.roles == ["admin"]
    assert created.name is None
