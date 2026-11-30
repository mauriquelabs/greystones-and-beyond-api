import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


async def test_health_and_correlation_id(client: AsyncClient) -> None:
    response = await client.get("/v1/health", headers={"X-Request-ID": "req-health-1"})
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "connected"}
    assert response.headers["x-request-id"] == "req-health-1"

    missing = await client.get("/v1/events/missing-event", headers={"X-Request-ID": "req-missing"})
    assert missing.status_code == 404
    body = missing.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["request_id"] == "req-missing"
    assert missing.headers["x-request-id"] == "req-missing"


async def test_health_reports_database_unavailable(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = db_session.execute

    async def execute(statement: object, *args: object, **kwargs: object) -> object:
        sql = getattr(statement, "text", str(statement))
        if isinstance(sql, str) and "SELECT 1" in sql:
            raise OSError("connection refused")
        return await original(statement, *args, **kwargs)

    monkeypatch.setattr(db_session, "execute", execute)
    response = await client.get("/v1/health", headers={"X-Request-ID": "req-db-down"})
    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert body["error"]["message"] == "Database unavailable"
    assert body["error"]["request_id"] == "req-db-down"
    assert response.headers["x-request-id"] == "req-db-down"
