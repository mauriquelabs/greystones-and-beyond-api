from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from wellness_api.modules.events.models import Venue
from wellness_api.shared.db import get_db, on_after_commit


async def test_a_failed_request_rolls_back_and_skips_deferred_work(
    engine: AsyncEngine,
) -> None:
    sent: list[str] = []

    async def send_mail() -> None:
        sent.append("sent")

    session_gen = get_db()
    session = await anext(session_gen)
    session.add(Venue(name="Rolled Back Hall", locality="Greystones"))
    await session.flush()
    on_after_commit(session, send_mail)

    with pytest.raises(RuntimeError, match="request failed"):
        await session_gen.athrow(RuntimeError("request failed"))

    assert sent == []
    async with engine.connect() as connection:
        count = await connection.scalar(
            text("SELECT count(*) FROM venues WHERE name = 'Rolled Back Hall'")
        )
    assert int(count or 0) == 0
