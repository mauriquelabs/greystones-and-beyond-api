"""The homepage snapshot imports the live Coming Up Next list once, then updates it."""

from __future__ import annotations

from decimal import Decimal

from httpx import AsyncClient
from scripts.wix.import_site_events import SITE_EVENTS, import_site_events
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.events.models import Event, TicketType, Venue


async def test_homepage_events_import_once_and_update_in_place(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    assert await import_site_events(db_session) == len(SITE_EVENTS)

    listed = await client.get("/v1/events")
    assert listed.status_code == 200
    data = listed.json()["data"]
    assert [item["slug"] for item in data] == [spec.slug for spec in SITE_EVENTS]

    by_slug = {item["slug"]: item for item in data}
    christmas = by_slug["christmas-market-and-celebration-at-woodstock-house-druids-glen"]
    ladies = by_slug["ladies-night-at-shamrock-saunas"]
    sauna = by_slug["sauna-for-them-just-for-men"]
    rowing = by_slug["intro-to-greystones-community-rowing"]
    valentine = by_slug["valentines-reformer-pilates-self-love-compassion"]

    assert christmas["kind"] == "free_rsvp"
    assert christmas["ticket_types"] == []
    assert christmas["venue"]["name"] == "Woodstock House"
    assert christmas["venue"]["locality"] == "Newtown Mount Kennedy"
    assert christmas["starts_at"].startswith("2026-12-09T19:00:00")
    assert "Christmas Celebrations at Woodstock House" in christmas["description"]

    assert ladies["kind"] == "paid_ticket"
    assert ladies["ticket_types"][0]["name"] == "General Admission"
    assert ladies["ticket_types"][0]["price_cents"] == 2000
    assert ladies["venue"]["id"] == sauna["venue"]["id"]
    assert ladies["venue"]["name"] == "Shamrock Saunas"
    assert sauna["ticket_types"][0]["price_cents"] == 2000

    assert rowing["kind"] == "paid_ticket"
    assert rowing["ticket_types"][0]["price_cents"] == 0
    assert rowing["venue"]["locality"] == "Greystones"
    assert "Scouts Hall" in rowing["description"]

    assert valentine["membership_offer"] is True
    assert valentine["kind"] == "paid_ticket"
    assert valentine["ticket_types"][0]["price_cents"] == 2200
    assert valentine["venue"]["name"] == "Repower Pilates - Strength Training - Ph"
    assert valentine["cover_image"]["url"].endswith("~mv2.jpg")

    shamrock = await db_session.scalar(
        select(func.count()).select_from(Venue).where(Venue.wix_id == "wix-venue-shamrock-saunas")
    )
    assert shamrock == 1
    coords = await db_session.scalar(
        select(Venue.geo_lat).where(Venue.wix_id == "wix-venue-woodstock-house")
    )
    assert coords == Decimal("53.095394")

    christmas_row = await db_session.scalar(
        select(Event).where(Event.wix_id == "782b0b1b-28cc-4ae9-b6ae-02cb97920459")
    )
    assert christmas_row is not None
    christmas_row.summary = "replaced"
    ticket = await db_session.scalar(
        select(TicketType).where(TicketType.event_id == valentine["id"])
    )
    assert ticket is not None
    ticket.price_cents = 1
    await db_session.flush()

    assert await import_site_events(db_session) == len(SITE_EVENTS)
    await db_session.refresh(christmas_row)
    await db_session.refresh(ticket)
    assert christmas_row.summary.startswith("We are so excited")
    assert ticket.price_cents == 2200

    again = await client.get("/v1/events")
    assert [item["slug"] for item in again.json()["data"]] == [spec.slug for spec in SITE_EVENTS]
    event_count = await db_session.scalar(
        select(func.count()).select_from(Event).where(Event.wix_id.is_not(None))
    )
    assert event_count == len(SITE_EVENTS)
