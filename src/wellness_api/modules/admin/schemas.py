"""Operator payloads. Re-exported here so the admin router stays inside this module."""

from wellness_api.modules.communications.schemas import (
    ContactRecord,
    EnquiryRead,
    EnquiryUpdate,
)
from wellness_api.modules.content.schemas import (
    ArticleCreate,
    ArticleRead,
    ArticleUpdate,
    MediaCreate,
    MediaRead,
    MediaUpdate,
    PartnerCreate,
    PartnerRead,
    PartnerUpdate,
)
from wellness_api.modules.directory.schemas import (
    CategoryCreate,
    CategoryRead,
    CategoryUpdate,
    ListingCreate,
    ListingRead,
    ListingUpdate,
)
from wellness_api.modules.events.schemas import (
    EventCreate,
    EventRead,
    EventUpdate,
    RegistrationRead,
    TicketTypeCreate,
    TicketTypeRead,
    TicketTypeUpdate,
    VenueCreate,
    VenueRead,
    VenueUpdate,
)
from wellness_api.modules.memberships.schemas import PlanCreate, PlanRead, PlanUpdate

__all__ = [
    "ArticleCreate",
    "ArticleRead",
    "ArticleUpdate",
    "CategoryCreate",
    "CategoryRead",
    "CategoryUpdate",
    "ContactRecord",
    "EnquiryRead",
    "EnquiryUpdate",
    "EventCreate",
    "EventRead",
    "EventUpdate",
    "ListingCreate",
    "ListingRead",
    "ListingUpdate",
    "MediaCreate",
    "MediaRead",
    "MediaUpdate",
    "PartnerCreate",
    "PartnerRead",
    "PartnerUpdate",
    "PlanCreate",
    "PlanRead",
    "PlanUpdate",
    "RegistrationRead",
    "TicketTypeCreate",
    "TicketTypeRead",
    "TicketTypeUpdate",
    "VenueCreate",
    "VenueRead",
    "VenueUpdate",
]
