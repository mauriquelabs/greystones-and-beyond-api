from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from wellness_api.modules.content.schemas import MediaRead

EventKind = Literal["free_rsvp", "paid_ticket", "members_offer"]
EventStatus = Literal["draft", "published", "archived"]
RegistrationStatus = Literal["confirmed", "pending_payment", "cancelled", "waitlisted"]
RegistrationSource = Literal["site", "app", "admin"]


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        raise ValueError("datetime must include a timezone")
    return value


class VenueRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    address: str | None
    locality: str
    geo_lat: float | None = None
    geo_lng: float | None = None
    created_at: datetime
    updated_at: datetime


class VenueCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    locality: str = Field(min_length=1, max_length=120)
    geo_lat: float | None = None
    geo_lng: float | None = None
    wix_id: str | None = Field(default=None, max_length=128)


class VenueUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    locality: str | None = Field(default=None, min_length=1, max_length=120)
    geo_lat: float | None = None
    geo_lng: float | None = None


class TicketTypeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_id: UUID
    name: str
    price_cents: int
    currency: str
    quantity_total: int | None
    spots_remaining: int | None = None
    created_at: datetime
    updated_at: datetime


class TicketTypeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    name: str = Field(min_length=1, max_length=120)
    price_cents: int = Field(ge=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3)
    quantity_total: int | None = Field(default=None, ge=0)


class TicketTypeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    price_cents: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    quantity_total: int | None = Field(default=None, ge=0)


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    slug: str
    summary: str
    description: str
    starts_at: datetime
    ends_at: datetime | None
    venue_id: UUID | None
    venue: VenueRead | None = None
    cover_media_id: UUID | None
    cover_image: MediaRead | None = None
    kind: str
    capacity: int | None
    spots_remaining: int | None = None
    membership_offer: bool
    status: str
    published_at: datetime | None
    ticket_types: list[TicketTypeRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class EventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=255)
    slug: str | None = Field(default=None, min_length=1, max_length=255)
    summary: str
    description: str
    starts_at: datetime
    ends_at: datetime | None = None
    venue_id: UUID | None = None
    cover_media_id: UUID | None = None
    kind: EventKind
    capacity: int | None = Field(default=None, ge=0)
    membership_offer: bool = False
    wix_id: str | None = Field(default=None, max_length=128)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def timezone_required(cls, value: datetime | None) -> datetime | None:
        return _aware(value)


class EventUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=255)
    slug: str | None = Field(default=None, min_length=1, max_length=255)
    summary: str | None = None
    description: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    venue_id: UUID | None = None
    cover_media_id: UUID | None = None
    kind: EventKind | None = None
    capacity: int | None = Field(default=None, ge=0)
    membership_offer: bool | None = None

    @field_validator("starts_at", "ends_at")
    @classmethod
    def timezone_required(cls, value: datetime | None) -> datetime | None:
        return _aware(value)


class RegistrationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_id: UUID
    user_id: UUID | None
    ticket_type_id: UUID | None
    email: EmailStr
    name: str
    status: str
    source: str
    created_at: datetime
    updated_at: datetime


class RegistrationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    name: str = Field(min_length=1, max_length=120)
    ticket_type_id: UUID | None = None
    source: RegistrationSource = "site"

    @field_validator("email", mode="before")
    @classmethod
    def strip_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value
