from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.shared.db import on_after_commit, run_after_commit_callbacks


async def test_a_failed_after_commit_callback_does_not_stop_later_ones(
    db_session: AsyncSession,
) -> None:
    ran: list[str] = []

    async def fail() -> None:
        ran.append("fail")
        raise RuntimeError("queue down")

    async def later() -> None:
        ran.append("later")

    on_after_commit(db_session, fail)
    on_after_commit(db_session, later)
    await run_after_commit_callbacks(db_session)

    assert ran == ["fail", "later"]
    assert db_session.info["after_commit"] == []
