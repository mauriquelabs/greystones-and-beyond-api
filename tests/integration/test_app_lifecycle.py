from __future__ import annotations

import pytest
from fastapi import FastAPI
from starlette.types import Message, Receive, Scope, Send

from wellness_api.main import CorrelationMiddleware, lifespan
from wellness_api.modules.communications.tasks import procrastinate_app


async def test_lifespan_closes_the_queue_when_the_app_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    async def open_async() -> None:
        events.append("open")

    async def close_async() -> None:
        events.append("close")

    monkeypatch.setattr(procrastinate_app, "open_async", open_async)
    monkeypatch.setattr(procrastinate_app, "close_async", close_async)

    with pytest.raises(RuntimeError, match="startup failed"):
        async with lifespan(FastAPI()):
            events.append("running")
            raise RuntimeError("startup failed")

    assert events == ["open", "running", "close"]


async def test_correlation_middleware_passes_non_http_scopes_through() -> None:
    seen: list[str] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        seen.append(scope["type"])
        assert "headers" not in scope
        await send({"type": "lifespan.startup.complete"})

    sent: list[str] = []

    async def receive() -> Message:
        return {"type": "lifespan.startup"}

    async def send(message: Message) -> None:
        sent.append(str(message["type"]))

    await CorrelationMiddleware(app)({"type": "lifespan"}, receive, send)
    assert seen == ["lifespan"]
    assert sent == ["lifespan.startup.complete"]
