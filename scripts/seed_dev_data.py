"""Load a small Greystones sample covering slices B1–B3."""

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


async def _run() -> None:
    async with get_sessionmaker()() as session:
        media = await session.scalar(
            select(MediaAsset).where(MediaAsset.url == "https://cdn.example/greystones-cover.jpg")
        )
        if media is None:
            media = MediaAsset(
                url="https://cdn.example/greystones-cover.jpg",
                alt="South beach at Greystones",
                kind="image",
            )
            session.add(media)
            await session.flush()

        venue = await session.scalar(select(Venue).where(Venue.name == "Shoreline Studio"))
        if venue is None:
            venue = Venue(
                name="Shoreline Studio",
                address="Church Road",
                locality="Greystones",
                wix_id="wix-venue-shoreline",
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
                cover_media_id=media.id,
                kind="free_rsvp",
                capacity=20,
                membership_offer=False,
                status="published",
                published_at=datetime.now(UTC),
                wix_id="wix-event-friday-swim",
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

        draft = await session.scalar(select(Event).where(Event.slug == "draft-cliff-walk"))
        if draft is None:
            session.add(
                Event(
                    title="Draft Cliff Walk",
                    slug="draft-cliff-walk",
                    summary="Not ready to publish.",
                    description="Operator notes only.",
                    starts_at=datetime.now(UTC) + timedelta(days=12),
                    kind="free_rsvp",
                    status="draft",
                    wix_id="wix-event-draft-walk",
                )
            )

        category = await session.scalar(select(Category).where(Category.slug == "yoga"))
        if category is None:
            category = Category(name="Yoga", slug="yoga", kind="practice", wix_id="wix-cat-yoga")
            session.add(category)
            await session.flush()

        listing = await session.scalar(
            select(Listing).where(Listing.slug == slugify("Niamh Byrne"))
        )
        if listing is None:
            listing = Listing(
                kind="practitioner",
                name="Niamh Byrne",
                slug=slugify("Niamh Byrne"),
                summary="Breathwork and yoga.",
                description="Studio and beach sessions in Greystones.",
                locality="Greystones",
                featured=True,
                cover_media_id=media.id,
                status="published",
                published_at=datetime.now(UTC),
                wix_id="wix-listing-niamh",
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
                    cover_media_id=media.id,
                    status="published",
                    published_at=datetime.now(UTC),
                    wix_id="wix-article-winter",
                )
            )

        partner = await session.scalar(select(Partner).where(Partner.name == "Local Roasters"))
        if partner is None:
            session.add(
                Partner(
                    name="Local Roasters",
                    logo_media_id=media.id,
                    url="https://example.com/roasters",
                    sort_order=1,
                    status="published",
                    published_at=datetime.now(UTC),
                    wix_id="wix-partner-roasters",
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
                benefit_copy=["Member rates on listed events"],
                status="published",
                published_at=datetime.now(UTC),
            )
            plan.entitlements.append(
                Entitlement(code="member_rates", description="Member pricing on partner events")
            )
            session.add(plan)

        await session.commit()
        print("dev data ready")
    await dispose_engine()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
