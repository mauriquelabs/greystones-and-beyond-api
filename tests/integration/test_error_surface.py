from __future__ import annotations

from httpx import ASGITransport, AsyncClient
from starlette.exceptions import HTTPException as StarletteHTTPException

from wellness_api.main import create_app


async def test_unexpected_errors_stay_generic_and_http_errors_keep_the_contract() -> None:
    application = create_app()

    @application.get("/boom")
    async def boom() -> dict[str, str]:
        raise RuntimeError("sql-password-should-not-leak")

    @application.get("/conflict-detail")
    async def conflict_detail() -> None:
        raise StarletteHTTPException(status_code=409, detail={"reason": "hidden-reason"})

    # Starlette sends the 500 body, then re-raises so servers can log it.
    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        failed = await client.get("/boom", headers={"X-Request-ID": "req-boom"})
        conflict = await client.get("/conflict-detail", headers={"X-Request-ID": "req-conflict"})
        missing = await client.get("/missing", headers={"X-Request-ID": "req-missing-route"})

    assert failed.status_code == 500
    body = failed.json()["error"]
    assert body["code"] == "INTERNAL_ERROR"
    assert body["message"] == "Internal server error"
    # The server-error middleware runs this handler after correlation context resets.
    assert isinstance(body["request_id"], str)
    assert "sql-password-should-not-leak" not in failed.text

    assert conflict.status_code == 409
    conflict_body = conflict.json()["error"]
    assert conflict_body["code"] == "CONFLICT"
    assert conflict_body["message"] == "Request failed"
    assert conflict_body["request_id"] == "req-conflict"
    assert "hidden-reason" not in conflict.text

    assert missing.status_code == 404
    missing_body = missing.json()["error"]
    assert missing_body["code"] == "NOT_FOUND"
    assert missing_body["request_id"] == "req-missing-route"
