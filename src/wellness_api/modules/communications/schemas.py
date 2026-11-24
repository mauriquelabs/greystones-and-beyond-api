from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

EnquiryTopic = Literal["experience", "business", "practitioner", "other"]
EnquiryStatus = Literal["new", "closed"]


def _strip_email(value: object) -> object:
    if isinstance(value, str):
        return value.strip()
    return value


class NewsletterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    source: str = Field(default="site_footer", max_length=64)

    @field_validator("email", mode="before")
    @classmethod
    def strip_email(cls, value: object) -> object:
        return _strip_email(value)


class Subscribed(BaseModel):
    subscribed: bool = True


class EnquiryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)
    topic: EnquiryTopic
    body: str = Field(min_length=1)

    @field_validator("email", mode="before")
    @classmethod
    def strip_email(cls, value: object) -> object:
        return _strip_email(value)


class EnquiryCreated(BaseModel):
    id: UUID
    created_at: datetime


class EnquiryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: EmailStr
    phone: str | None
    topic: str
    body: str
    status: str
    created_at: datetime
    updated_at: datetime


class EnquiryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: EnquiryStatus


class ContactRecord(BaseModel):
    email: str
    name: str | None
    phone: str | None
    source: str
    marketing_opt_in: bool
