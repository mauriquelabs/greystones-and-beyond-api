from httpx import AsyncClient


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
