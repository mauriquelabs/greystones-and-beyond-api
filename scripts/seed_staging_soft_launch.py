"""Idempotent B1–B3 published catalogue for staging soft launch.

Safe to re-run: looks up existing rows by stable slug/code/name before insert.
Uses a real image URL for media (not example.com).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from wellness_api.modules.content.models import Article, MediaAsset, Partner
from wellness_api.modules.directory.models import Category, Listing
from wellness_api.modules.events.models import Event, TicketType, Venue
from wellness_api.modules.memberships.models import Entitlement, Plan
from wellness_api.shared.db import dispose_engine, get_sessionmaker
from wellness_api.shared.slugs import slugify

COVER_URL = "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?w=1200"
PARTNER_LOGO_URL = "https://images.unsplash.com/photo-1556742049-0cfed4f6a45d?w=400"


async def _media(session, url: str, alt: str) -> MediaAsset:
    media = await session.scalar(select(MediaAsset).where(MediaAsset.url == url))
    if media is None:
        media = MediaAsset(url=url, alt=alt, kind="image")
        session.add(media)
        await session.flush()
    return media


async def _run() -> None:
    async with get_sessionmaker()() as session:
        cover = await _media(session, COVER_URL, "Greystones shoreline")
        partner_logo = await _media(session, PARTNER_LOGO_URL, "Partner logo placeholder")

        venue = await session.scalar(select(Venue).where(Venue.name == "Shoreline Studio"))
        if venue is None:
            venue = Venue(
                name="Shoreline Studio",
                address="Church Road",
                locality="Greystones",
                wix_id="staging-venue-shoreline",
            )
            session.add(venue)
            await session.flush()

        event = await session.scalar(select(Event).where(Event.slug == "friday-sea-swim"))
        if event is None:
            event = Event(
                title="Friday Sea Swim",
                slug="friday-sea-swim",
                summary="A guided swim from the south beach.",
                description="Meet at the steps. Towels and a hot drink afterwards.",
                starts_at=datetime.now(UTC) + timedelta(days=5),
                venue_id=venue.id,
                cover_media_id=cover.id,
                kind="free_rsvp",
                capacity=20,
                membership_offer=False,
                status="published",
                published_at=datetime.now(UTC),
                wix_id="staging-event-friday-swim",
            )
            session.add(event)
            await session.flush()
            session.add(
                TicketType(
                    event_id=event.id,
                    name="Guest",
                    price_cents=0,
                    quantity_total=20,
                )
            )
        elif event.starts_at < datetime.now(UTC):
            # Keep soft-launch event bookable if this script is re-run later.
            event.starts_at = datetime.now(UTC) + timedelta(days=5)
            if event.status != "published":
                event.status = "published"
                event.published_at = datetime.now(UTC)

        category = await session.scalar(select(Category).where(Category.slug == "yoga"))
        if category is None:
            category = Category(
                name="Yoga",
                slug="yoga",
                kind="practice",
                wix_id="staging-cat-yoga",
            )
            session.add(category)
            await session.flush()

        listing_slug = slugify("Niamh Byrne")
        listing = await session.scalar(select(Listing).where(Listing.slug == listing_slug))
        if listing is None:
            listing = Listing(
                kind="practitioner",
                name="Niamh Byrne",
                slug=listing_slug,
                summary="Breathwork and yoga.",
                description="Studio and beach sessions in Greystones.",
                locality="Greystones",
                featured=True,
                cover_media_id=cover.id,
                status="published",
                published_at=datetime.now(UTC),
                wix_id="staging-listing-niamh",
            )
            listing.categories = [category]
            session.add(listing)

        article = await session.scalar(select(Article).where(Article.slug == "winter-swimming"))
        if article is None:
            session.add(
                Article(
                    title="Winter Swimming",
                    slug="winter-swimming",
                    excerpt="How to start cold-water swimming.",
                    body="Begin with a short dip and warm up slowly.",
                    author_name="Editorial",
                    tags=["sea"],
                    cover_media_id=cover.id,
                    status="published",
                    published_at=datetime.now(UTC),
                    wix_id="staging-article-winter",
                )
            )

        partner = await session.scalar(select(Partner).where(Partner.name == "Local Roasters"))
        if partner is None:
            session.add(
                Partner(
                    name="Local Roasters",
                    logo_media_id=partner_logo.id,
                    url="https://thewellnesshubireland.com",
                    sort_order=1,
                    status="published",
                    published_at=datetime.now(UTC),
                    wix_id="staging-partner-roasters",
                )
            )

        plan = await session.scalar(select(Plan).where(Plan.code == "wellness_pass"))
        if plan is None:
            plan = Plan(
                code="wellness_pass",
                name="Wellness Pass",
                interval="year",
                price_cents=12000,
                currency="EUR",
                benefit_copy=["Member rates on listed events", "Directory listing for practitioners"],
                status="published",
                published_at=datetime.now(UTC),
            )
            plan.entitlements.append(
                Entitlement(code="member_rates", description="Member pricing on partner events")
            )
            session.add(plan)

        await session.commit()
        print("staging soft-launch catalogue ready")
    await dispose_engine()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
