from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

EntitlementCode = Literal["member_rates", "directory_listing", "event_offers"]
PlanStatus = Literal["draft", "published", "archived"]


class EntitlementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    plan_id: UUID
    code: str
    description: str


class EntitlementInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: EntitlementCode
    description: str = Field(min_length=1, max_length=255)


class PlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    interval: str
    price_cents: int
    currency: str
    benefit_copy: list[str]
    status: str
    published_at: datetime | None
    entitlements: list[EntitlementRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PlanCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    interval: str = Field(default="year", max_length=20)
    price_cents: int = Field(ge=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3)
    benefit_copy: list[str] = Field(default_factory=list)
    entitlements: list[EntitlementInput] = Field(default_factory=list)


class PlanUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    interval: str | None = Field(default=None, max_length=20)
    price_cents: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    benefit_copy: list[str] | None = None
    entitlements: list[EntitlementInput] | None = None
