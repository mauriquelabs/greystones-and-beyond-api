"""The homepage snapshot imports the live Coming Up Next list once, then updates it."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from httpx import AsyncClient
from scripts.wix import import_site_events as site_events
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.content.models import MediaAsset
from wellness_api.modules.events.models import Event, TicketType, Venue

SITE_EVENTS = site_events.SITE_EVENTS
import_site_events = site_events.import_site_events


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


async def test_import_rejects_a_snapshot_that_cannot_be_stored(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ladies = next(spec for spec in SITE_EVENTS if spec.kind == "paid_ticket" and spec.ticket)
    christmas = next(spec for spec in SITE_EVENTS if spec.kind == "free_rsvp")
    inconsistent = (
        (replace(ladies, ticket=None), "needs a ticket"),
        (replace(christmas, ticket=ladies.ticket), "cannot take a ticket"),
        (
            replace(ladies, kind="members_offer", membership_offer=False),
            "needs membership_offer",
        ),
        (replace(christmas, starts_at="2026-12-09T19:00:00"), "must include a timezone"),
    )
    for spec, message in inconsistent:
        monkeypatch.setattr(site_events, "SITE_EVENTS", (spec,))
        with pytest.raises(RuntimeError, match=message):
            await import_site_events(db_session)

    stored = await db_session.scalar(select(func.count()).select_from(Event))
    assert stored == 0


async def test_members_offer_snapshot_keeps_its_ticket(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ladies = next(spec for spec in SITE_EVENTS if spec.slug == "ladies-night-at-shamrock-saunas")
    spec = replace(ladies, kind="members_offer", membership_offer=True)
    monkeypatch.setattr(site_events, "SITE_EVENTS", (spec,))

    assert await import_site_events(db_session) == 1

    event = await db_session.scalar(select(Event).where(Event.wix_id == spec.wix_id))
    assert event is not None
    assert event.kind == "members_offer"
    assert event.membership_offer is True
    ticket = await db_session.scalar(select(TicketType).where(TicketType.event_id == event.id))
    assert ticket is not None
    assert ticket.price_cents == 2000
    assert ticket.currency == "EUR"


async def test_import_refuses_a_slug_owned_by_another_event(db_session: AsyncSession) -> None:
    spec = SITE_EVENTS[0]
    existing = Event(
        title="Operator event",
        slug=spec.slug,
        summary="Keep this",
        description="Keep this",
        starts_at=datetime(2026, 6, 1, tzinfo=UTC),
        kind="free_rsvp",
        membership_offer=False,
        status="published",
        published_at=datetime(2026, 5, 1, tzinfo=UTC),
    )
    db_session.add(existing)
    await db_session.flush()

    with pytest.raises(RuntimeError, match="already used by another event"):
        await import_site_events(db_session)

    await db_session.refresh(existing)
    assert existing.title == "Operator event"
    assert existing.summary == "Keep this"
    assert existing.wix_id is None
    imported = await db_session.scalar(select(Event).where(Event.wix_id == spec.wix_id))
    assert imported is None
    stored = await db_session.scalar(select(func.count()).select_from(Event))
    assert stored == 1


async def test_shared_image_url_reuses_one_media_asset(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = SITE_EVENTS[0]
    second = replace(SITE_EVENTS[1], image_url=first.image_url)
    monkeypatch.setattr(site_events, "SITE_EVENTS", (first, second))

    assert await import_site_events(db_session) == 2

    events = list(
        await db_session.scalars(
            select(Event).where(Event.wix_id.in_([first.wix_id, second.wix_id]))
        )
    )
    assert len(events) == 2
    assert events[0].cover_media_id == events[1].cover_media_id
    shared = await db_session.scalar(
        select(func.count()).select_from(MediaAsset).where(MediaAsset.url == first.image_url)
    )
    assert shared == 1


async def test_reimport_restores_the_snapshot_and_keeps_ticket_capacity(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    ladies = next(spec for spec in SITE_EVENTS if spec.slug == "ladies-night-at-shamrock-saunas")
    rowing = next(
        spec for spec in SITE_EVENTS if spec.slug == "intro-to-greystones-community-rowing"
    )
    assert ladies.ticket is not None
    assert await import_site_events(db_session) == len(SITE_EVENTS)

    event = await db_session.scalar(select(Event).where(Event.wix_id == ladies.wix_id))
    assert event is not None
    venue = await db_session.get(Venue, event.venue_id)
    media = await db_session.get(MediaAsset, event.cover_media_id)
    ticket = await db_session.scalar(select(TicketType).where(TicketType.event_id == event.id))
    rowing_event = await db_session.scalar(select(Event).where(Event.wix_id == rowing.wix_id))
    assert venue is not None
    assert media is not None
    assert ticket is not None
    assert rowing_event is not None
    removed_ticket_id = rowing_event.ticket_types[0].id
    rowing_event_id = rowing_event.id
    rowing_event.ticket_types.clear()

    event.status = "archived"
    event.published_at = datetime(2020, 1, 1, tzinfo=UTC)
    event.kind = "free_rsvp"
    event.membership_offer = True
    event.slug = "temporarily-renamed"
    venue.name = "Changed venue"
    venue.address = "Changed address"
    venue.geo_lat = Decimal("1.000000")
    venue.geo_lng = Decimal("2.000000")
    media.alt = "Changed alt"
    media.width = 1
    media.height = 2
    media.kind = "file"
    ticket.price_cents = 1
    ticket.currency = "USD"
    ticket.quantity_total = 25
    event_id = event.id
    kept_ticket_id = ticket.id
    await db_session.flush()

    hidden = await client.get("/v1/events")
    assert hidden.status_code == 200
    hidden_slugs = [item["slug"] for item in hidden.json()["data"]]
    assert ladies.slug not in hidden_slugs
    assert "temporarily-renamed" not in hidden_slugs

    assert await import_site_events(db_session) == len(SITE_EVENTS)
    db_session.expire_all()

    restored = await db_session.scalar(select(Event).where(Event.wix_id == ladies.wix_id))
    assert restored is not None
    assert restored.id == event_id
    assert restored.status == "published"
    assert restored.kind == "paid_ticket"
    assert restored.membership_offer is False
    assert restored.slug == ladies.slug
    assert restored.published_at == datetime.fromisoformat(ladies.published_at)
    restored_venue = await db_session.get(Venue, restored.venue_id)
    restored_media = await db_session.get(MediaAsset, restored.cover_media_id)
    restored_ticket = await db_session.scalar(
        select(TicketType).where(TicketType.event_id == restored.id)
    )
    assert restored_venue is not None
    assert restored_venue.name == ladies.venue.name
    assert restored_venue.address == ladies.venue.address
    assert restored_venue.geo_lat == Decimal(ladies.venue.geo_lat)
    assert restored_venue.geo_lng == Decimal(ladies.venue.geo_lng)
    assert restored_media is not None
    assert restored_media.alt == ladies.title
    assert restored_media.width == ladies.image_width
    assert restored_media.height == ladies.image_height
    assert restored_media.kind == "image"
    assert restored_ticket is not None
    assert restored_ticket.id == kept_ticket_id
    assert restored_ticket.price_cents == ladies.ticket.price_cents
    assert restored_ticket.currency == "EUR"
    assert restored_ticket.quantity_total == 25

    rowing_tickets = list(
        await db_session.scalars(select(TicketType).where(TicketType.event_id == rowing_event_id))
    )
    assert len(rowing_tickets) == 1
    assert rowing_tickets[0].id != removed_ticket_id
    assert rowing_tickets[0].price_cents == 0
    assert rowing_tickets[0].currency == "EUR"
    assert rowing_tickets[0].quantity_total is None

    visible = await client.get(f"/v1/events/{ladies.slug}")
    assert visible.status_code == 200
    body = visible.json()["data"]
    assert body["kind"] == "paid_ticket"
    assert body["membership_offer"] is False
    assert body["status"] == "published"
    assert body["venue"]["name"] == "Shamrock Saunas"
    assert body["cover_image"]["alt"] == ladies.title
    assert body["cover_image"]["kind"] == "image"
    assert body["ticket_types"][0]["price_cents"] == 2000
    assert body["ticket_types"][0]["currency"] == "EUR"
    assert body["ticket_types"][0]["quantity_total"] == 25
    assert body["ticket_types"][0]["spots_remaining"] == 25
