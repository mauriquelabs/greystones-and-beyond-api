from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from wellness_api.modules.identity.roles import AssignableRole


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    name: str | None
    phone: str | None
    roles: list[str]
    locale: str
    marketing_opt_in: bool
    email_verified_at: datetime | None
    created_at: datetime
    updated_at: datetime


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1)

    @field_validator("email", mode="before")
    @classmethod
    def strip_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class TokenData(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead


class CreateAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    role: AssignableRole

    @field_validator("email", mode="before")
    @classmethod
    def strip_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class MarketingContact(BaseModel):
    email: str
    name: str | None
    phone: str | None
