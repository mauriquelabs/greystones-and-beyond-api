"""Create or update an admin user."""

from __future__ import annotations

import argparse
import asyncio

from wellness_api.modules.identity.service import upsert_admin
from wellness_api.shared.db import dispose_engine, get_sessionmaker


async def _run(email: str, password: str, name: str) -> None:
    async with get_sessionmaker()() as session:
        user = await upsert_admin(session, email=email, password=password, name=name)
        await session.commit()
        print(f"admin {user.email} id={user.id}")
    await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or update an admin user")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--name", default="Admin")
    args = parser.parse_args()
    asyncio.run(_run(args.email, args.password, args.name))


if __name__ == "__main__":
    main()
