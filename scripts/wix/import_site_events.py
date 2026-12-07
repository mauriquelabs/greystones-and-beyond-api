"""Upsert the events listed under Coming Up Next on thewellnesshubireland.com.

Snapshot of https://www.thewellnesshubireland.com/ on 7 December 2026 (Europe/Dublin).
Wix event ids are stored on ``events.wix_id``. Venues have no separate Wix id, so
they use a stable place key and are shared when two events use the same place.
A second run updates those rows and leaves the events published.

Ticket prices are the amount shown on the ticket, in cents, without Wix's service
fee. Ticketed events, including the €0 rowing ticket, are ``paid_ticket``. The
Christmas market is an RSVP with no ticket, so it is ``free_rsvp``. Valentine's
keeps ``paid_ticket`` and sets ``membership_offer`` because the page sells a €22
ticket and also shows the membership ribbon. The page does not publish a capacity.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.content.models import MediaAsset
from wellness_api.modules.events.models import Event, TicketType, Venue
from wellness_api.shared.db import dispose_engine, get_sessionmaker

Kind = Literal["free_rsvp", "paid_ticket", "members_offer"]


@dataclass(frozen=True)
class VenueSpec:
    wix_id: str
    name: str
    address: str
    locality: str
    geo_lat: str
    geo_lng: str


@dataclass(frozen=True)
class TicketSpec:
    name: str
    price_cents: int


@dataclass(frozen=True)
class EventSpec:
    wix_id: str
    title: str
    slug: str
    summary: str
    description: str
    starts_at: str
    ends_at: str
    published_at: str
    venue: VenueSpec
    image_url: str
    image_width: int
    image_height: int
    kind: Kind
    membership_offer: bool
    ticket: TicketSpec | None = None


_SHAMROCK = VenueSpec(
    wix_id="wix-venue-shamrock-saunas",
    name="Shamrock Saunas",
    address="Newcastle Rd, Newcastle Middle, Newcastle, Co. Wicklow, A63 Y673, Ireland",
    locality="Newcastle",
    geo_lat="53.071408",
    geo_lng="-6.065047",
)

# Order matches the homepage list, which is also start-time order.
SITE_EVENTS: tuple[EventSpec, ...] = (
    EventSpec(
        wix_id="782b0b1b-28cc-4ae9-b6ae-02cb97920459",
        title="Christmas Market and Celebration at Woodstock House Druids Glen",
        slug="christmas-market-and-celebration-at-woodstock-house-druids-glen",
        summary=(
            "We are so excited to join the Christmas Market and The SPA Xmas Event and "
            "Celebration at Woodstock House Druids Glen this year. We are hoping to have "
            "our Winter Edition of Greystones & Beyond Publication, Have few drinks, "
            "nibbles, chats and spend some time together to connect and enjoy good times."
        ),
        description=(
            "We hope you can make our new date 9th of December 2026 same place, same vibe✨ "
            "Christmas Celebrations at Woodstock House! 🎄\n\n"
            "We are so excited to be joining the Christmas Market and The Spa Christmas "
            "Celebration at the beautiful Woodstock House, Druids Glen, this year!\n\n"
            "If you haven't visited Woodstock House before, you're in for a treat! This "
            "gorgeous Georgian house is such a special setting, full of charm, character "
            "and elegance, and even more magical at Christmas.\n\n"
            "We're hoping to have our Winter Edition of Greystones & Beyond Magazine ready "
            "to share with you all!\n\n"
            "But most importantly, we'd love to bring our community together for a few "
            "festive drinks, delicious nibbles, lovely chats and some quality time to "
            "connect, catch up and celebrate the year.\n\n"
            "After all, that's what our community is all about, bringing people together, "
            "supporting local and creating beautiful moments along the way.\n\n"
            "Come along, bring a friend and enjoy a little Christmas magic with us! ❤️🎄\n\n"
            "We can't wait to see you there! x"
        ),
        starts_at="2026-12-09T19:00:00+00:00",
        ends_at="2026-12-09T21:00:00+00:00",
        published_at="2026-11-05T22:54:44.565000+00:00",
        venue=VenueSpec(
            wix_id="wix-venue-woodstock-house",
            name="Woodstock House",
            address=(
                "Woodstock Demesne, Druid's Glen, Woodstock Demesne, "
                "Newtown Mount Kennedy, Co. Wicklow, Ireland"
            ),
            locality="Newtown Mount Kennedy",
            geo_lat="53.095394",
            geo_lng="-6.078522",
        ),
        image_url=(
            "https://static.wixstatic.com/media/e633ea_d5cd884d8c824c729591d22c5eb9bd22~mv2.png"
        ),
        image_width=1854,
        image_height=2853,
        kind="free_rsvp",
        membership_offer=False,
    ),
    EventSpec(
        wix_id="25a8b66b-2abb-49ae-a00e-ab292d3620dd",
        title="Ladies Night at Shamrock Saunas",
        slug="ladies-night-at-shamrock-saunas",
        summary="Bubbles and chocolates a night of connection and women complicity",
        description="Bubbles and chocolates a night of connection and women complicity",
        starts_at="2026-12-10T19:00:00+00:00",
        ends_at="2026-12-10T21:00:00+00:00",
        published_at="2026-12-04T22:53:22.977000+00:00",
        venue=_SHAMROCK,
        image_url=(
            "https://static.wixstatic.com/media/11062b_2baa883429e741b1b7e749bdee238236~mv2.jpg"
        ),
        image_width=4502,
        image_height=3001,
        kind="paid_ticket",
        membership_offer=False,
        ticket=TicketSpec(name="General Admission", price_cents=2000),
    ),
    EventSpec(
        wix_id="efac0990-add4-44bc-a306-592fc50b32cf",
        title="Sauna for them just for men",
        slug="sauna-for-them-just-for-men",
        summary="Enjoy 0.0 Beer\nGo on the Lads",
        description="Enjoy 0.0 Beer\nGo on the Lads",
        starts_at="2026-12-17T19:00:00+00:00",
        ends_at="2026-12-17T21:00:00+00:00",
        published_at="2026-12-04T22:57:43.618000+00:00",
        venue=_SHAMROCK,
        image_url=(
            "https://static.wixstatic.com/media/11062b_fe72f19e3c4246d7926fa63b6758a74f~mv2.jpeg"
        ),
        image_width=7408,
        image_height=5304,
        kind="paid_ticket",
        membership_offer=False,
        ticket=TicketSpec(name="General Admission", price_cents=2000),
    ),
    EventSpec(
        wix_id="e5c139ee-51d4-4d96-89bd-c9904cb3e319",
        title="Intro to Greystones Community Rowing",
        slug="intro-to-greystones-community-rowing",
        summary=(
            "A group indoor rowing program that combines the full-body workout of rowing "
            "with body weight exercise and stretching that delivers measurables results."
        ),
        description=(
            "This event will take place at the Scouts Hall Church Road Greystones "
            "Hosted by Community Rowing"
        ),
        starts_at="2027-01-09T12:00:00+00:00",
        ends_at="2027-01-09T13:00:00+00:00",
        published_at="2026-11-03T17:13:26.750000+00:00",
        venue=VenueSpec(
            wix_id="wix-venue-church-road",
            name="Church Road",
            address="Church Rd, Rathdown Lower, Greystones, Co. Wicklow, Ireland",
            locality="Greystones",
            geo_lat="53.146728",
            geo_lng="-6.067099",
        ),
        image_url=(
            "https://static.wixstatic.com/media/e633ea_83b508c4163c4b36805abec7b40caaa3~mv2.jpg"
        ),
        image_width=1430,
        image_height=1113,
        kind="paid_ticket",
        membership_offer=False,
        ticket=TicketSpec(name="General Admission", price_cents=0),
    ),
    EventSpec(
        wix_id="4bc86dae-fff1-404f-90fa-a7a597a1ef7c",
        title="Valentine's Reformer Pilates | Self-Love & Compassion",
        slug="valentines-reformer-pilates-self-love-compassion",
        # Wix cuts this short description off at "treating yours" and stores no longer text.
        summary=(
            "This Valentine's, make time for YOU.\n\n"
            "Join us at Repowerme for a special Reformer Pilates experience dedicated to "
            "self-love, self-care and compassion.\n\n"
            "Take a moment to slow down, reconnect with your body and enjoy movement that "
            "builds strength, balance and confidence.\n\n"
            "Whether you're treating yours"
        ),
        description=(
            "This Valentine's, make time for YOU.\n\n"
            "Join us at Repowerme for a special Reformer Pilates experience dedicated to "
            "self-love, self-care and compassion.\n\n"
            "Take a moment to slow down, reconnect with your body and enjoy movement that "
            "builds strength, balance and confidence.\n\n"
            "Whether you're treating yours"
        ),
        starts_at="2027-02-12T18:00:00+00:00",
        ends_at="2027-02-12T20:00:00+00:00",
        published_at="2026-10-29T13:23:54.823000+00:00",
        venue=VenueSpec(
            wix_id="wix-venue-repower-pilates",
            name="Repower Pilates - Strength Training - Ph",
            address=(
                "17, 16 Southern Cross Rd, Kilruddery Demesne East, Bray, "
                "Co. Wicklow, A98 R9X0, Ireland"
            ),
            locality="Bray",
            geo_lat="53.185832",
            geo_lng="-6.099787",
        ),
        image_url=(
            "https://static.wixstatic.com/media/11062b_e4b434e185df4a0b898f23b4e092db49~mv2.jpg"
        ),
        image_width=2400,
        image_height=1792,
        kind="paid_ticket",
        membership_offer=True,
        ticket=TicketSpec(name="General Admission", price_cents=2200),
    ),
)


def _check(spec: EventSpec) -> None:
    if spec.kind == "paid_ticket" and spec.ticket is None:
        raise RuntimeError(f"{spec.slug} is paid_ticket and needs a ticket")
    if spec.kind == "free_rsvp" and spec.ticket is not None:
        raise RuntimeError(f"{spec.slug} is free_rsvp and cannot take a ticket")
    if spec.kind == "members_offer" and not spec.membership_offer:
        raise RuntimeError(f"{spec.slug} is members_offer and needs membership_offer")


def _when(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise RuntimeError(f"datetime must include a timezone: {value}")
    return parsed


async def _venue(session: AsyncSession, spec: VenueSpec) -> Venue:
    venue = await session.scalar(select(Venue).where(Venue.wix_id == spec.wix_id))
    if venue is None:
        venue = Venue(wix_id=spec.wix_id, name=spec.name, locality=spec.locality)
        session.add(venue)
    venue.name = spec.name
    venue.address = spec.address
    venue.locality = spec.locality
    venue.geo_lat = Decimal(spec.geo_lat)
    venue.geo_lng = Decimal(spec.geo_lng)
    await session.flush()
    return venue


async def _media(session: AsyncSession, spec: EventSpec) -> MediaAsset:
    media = await session.scalar(select(MediaAsset).where(MediaAsset.url == spec.image_url))
    if media is None:
        media = MediaAsset(url=spec.image_url, alt=spec.title, kind="image")
        session.add(media)
    media.alt = spec.title
    media.width = spec.image_width
    media.height = spec.image_height
    media.kind = "image"
    await session.flush()
    return media


async def _ticket(session: AsyncSession, event: Event, spec: TicketSpec) -> None:
    ticket = await session.scalar(
        select(TicketType).where(
            TicketType.event_id == event.id,
            TicketType.name == spec.name,
        )
    )
    if ticket is None:
        ticket = TicketType(event_id=event.id, name=spec.name, price_cents=spec.price_cents)
        session.add(ticket)
    ticket.name = spec.name
    ticket.price_cents = spec.price_cents
    ticket.currency = "EUR"
    await session.flush()


async def import_site_events(session: AsyncSession) -> int:
    """Insert or update the homepage snapshot. Returns the number of events."""
    for spec in SITE_EVENTS:
        _check(spec)
        taken = await session.scalar(select(Event).where(Event.slug == spec.slug))
        if taken is not None and taken.wix_id != spec.wix_id:
            raise RuntimeError(f"Slug '{spec.slug}' is already used by another event")

        venue = await _venue(session, spec.venue)
        media = await _media(session, spec)
        event = await session.scalar(select(Event).where(Event.wix_id == spec.wix_id))
        if event is None:
            event = Event(
                wix_id=spec.wix_id,
                title=spec.title,
                slug=spec.slug,
                summary=spec.summary,
                description=spec.description,
                starts_at=_when(spec.starts_at),
                kind=spec.kind,
                status="published",
            )
            session.add(event)
        event.title = spec.title
        event.slug = spec.slug
        event.summary = spec.summary
        event.description = spec.description
        event.starts_at = _when(spec.starts_at)
        event.ends_at = _when(spec.ends_at)
        event.venue_id = venue.id
        event.cover_media_id = media.id
        event.kind = spec.kind
        event.membership_offer = spec.membership_offer
        event.status = "published"
        event.published_at = _when(spec.published_at)
        await session.flush()
        if spec.ticket is not None:
            await _ticket(session, event, spec.ticket)
    return len(SITE_EVENTS)


async def _run() -> None:
    async with get_sessionmaker()() as session:
        count = await import_site_events(session)
        await session.commit()
        print(f"imported {count} site events")
        for spec in SITE_EVENTS:
            print(spec.slug)
    await dispose_engine()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
