from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.types import Message, Receive, Scope, Send

from wellness_api.config import get_settings
from wellness_api.modules.admin.router import router as admin_router
from wellness_api.modules.communications.router import router as communications_router
from wellness_api.modules.communications.tasks import procrastinate_app
from wellness_api.modules.content.router import router as content_router
from wellness_api.modules.directory.router import router as directory_router
from wellness_api.modules.events.router import router as events_router
from wellness_api.modules.identity.router import router as identity_router
from wellness_api.modules.memberships.router import router as memberships_router
from wellness_api.shared.db import get_db
from wellness_api.shared.errors import UnavailableError, register_exception_handlers
from wellness_api.shared.logging import configure_logging, correlation_id

logger = structlog.get_logger(__name__)


class CorrelationMiddleware:
    def __init__(self, app: Callable[[Scope, Receive, Send], Awaitable[None]]) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {key.decode().lower(): value.decode() for key, value in scope.get("headers", [])}
        request_id = headers.get("x-request-id") or str(uuid.uuid4())
        token = correlation_id.set(request_id)
        structlog.contextvars.bind_contextvars(correlation_id=request_id)

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = list(message.get("headers", []))
                response_headers.append((b"x-request-id", request_id.encode()))
                message["headers"] = response_headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            structlog.contextvars.unbind_contextvars("correlation_id")
            correlation_id.reset(token)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await procrastinate_app.open_async()
    try:
        yield
    finally:
        await procrastinate_app.close_async()


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(
        title="Greystones & Beyond API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(CorrelationMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)

    api = APIRouter(prefix="/v1")

    @api.get("/health")
    async def health(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
        try:
            await db.execute(text("SELECT 1"))
        except Exception as exc:
            logger.warning("health_db_unavailable", error=str(exc))
            raise UnavailableError("Database unavailable") from exc
        return {"status": "ok", "db": "connected"}

    api.include_router(identity_router)
    api.include_router(events_router)
    api.include_router(directory_router)
    api.include_router(memberships_router)
    api.include_router(content_router)
    api.include_router(communications_router)
    api.include_router(admin_router)
    app.include_router(api)
    return app


app = create_app()
