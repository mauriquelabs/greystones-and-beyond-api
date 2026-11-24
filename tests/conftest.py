from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import asyncpg
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://wellness:wellness@localhost:5432/wellness_test",
)
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["ENV"] = "test"

ROOT = Path(__file__).resolve().parents[1]


def _ensure_database() -> None:
    url = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")
    database = url.rsplit("/", 1)[-1].split("?", 1)[0]
    admin = url.rsplit("/", 1)[0] + "/postgres"

    async def create() -> None:
        connection = await asyncpg.connect(admin)
        try:
            exists = await connection.fetchval(
                "SELECT 1 FROM pg_database WHERE datname = $1",
                database,
            )
            if not exists:
                await connection.execute(f'CREATE DATABASE "{database}"')
        finally:
            await connection.close()

    asyncio.run(create())


_ensure_database()
subprocess.run(
    [sys.executable, "-m", "alembic", "upgrade", "head"],
    cwd=ROOT,
    check=True,
)

from wellness_api.main import create_app  # noqa: E402
from wellness_api.modules.communications.tasks import procrastinate_app  # noqa: E402
from wellness_api.modules.identity.models import User  # noqa: E402
from wellness_api.modules.identity.service import hash_password  # noqa: E402
from wellness_api.shared.db import (  # noqa: E402
    dispose_engine,
    get_db,
    get_engine,
    run_after_commit_callbacks,
)


@pytest.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    await procrastinate_app.open_async()
    db_engine = get_engine()
    yield db_engine
    await procrastinate_app.close_async()
    await dispose_engine()


@pytest.fixture
async def db_session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    application = create_app()

    async def override_db() -> AsyncIterator[AsyncSession]:
        try:
            yield db_session
            await db_session.commit()
        except Exception:
            await db_session.rollback()
            raise
        else:
            await run_after_commit_callbacks(db_session)

    application.dependency_overrides[get_db] = override_db
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
async def committed_client(engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    application = create_app()
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
    async with engine.begin() as connection:
        await connection.execute(
            text(
                """
                TRUNCATE TABLE
                    registrations,
                    idempotency_keys,
                    ticket_types,
                    events,
                    venues,
                    listing_media,
                    listing_categories,
                    listings,
                    categories,
                    articles,
                    partners,
                    media_assets,
                    entitlements,
                    plans,
                    newsletter_subscriptions,
                    enquiries,
                    users,
                    procrastinate_events,
                    procrastinate_periodic_defers,
                    procrastinate_jobs
                RESTART IDENTITY CASCADE
                """
            )
        )


async def add_user(
    db_session: AsyncSession,
    *,
    email: str,
    password: str,
    roles: list[str],
) -> User:
    user = User(
        email=email,
        name="Test User",
        password_hash=hash_password(password),
        roles=roles,
    )
    db_session.add(user)
    await db_session.commit()
    return user


async def login(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    response = await client.post(
        "/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    token = response.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def operator_headers(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    email: str = "ops@example.com",
    password: str = "operator-password",
) -> dict[str, str]:
    await add_user(db_session, email=email, password=password, roles=["operator"])
    return await login(client, email, password)
