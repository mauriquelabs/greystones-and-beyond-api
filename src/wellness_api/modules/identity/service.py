from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.config import get_settings
from wellness_api.modules.identity.models import User
from wellness_api.modules.identity.roles import ASSIGNABLE_ROLES, Role
from wellness_api.modules.identity.schemas import MarketingContact, UserRead
from wellness_api.shared.emails import normalize_email
from wellness_api.shared.errors import (
    ConflictError,
    ErrorDetail,
    NotFoundError,
    UnauthorizedError,
    ValidationDomainError,
)

_hasher = PasswordHash.recommended()
_ALGORITHM = "HS256"
# Used so missing users still pay the Argon2 verify cost (reduces timing leaks).
_DUMMY_PASSWORD_HASH = _hasher.hash("timing-dummy-password-not-a-real-user")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _hasher.verify(password, password_hash)


async def get_user(db: AsyncSession, user_id: UUID) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    return user


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    return await db.scalar(select(User).where(User.email == normalize_email(email)))


async def authenticate(db: AsyncSession, email: str, password: str) -> User:
    user = await get_user_by_email(db, email)
    password_hash = (
        user.password_hash
        if user is not None and user.password_hash is not None
        else _DUMMY_PASSWORD_HASH
    )
    valid = verify_password(password, password_hash)
    if user is None or user.password_hash is None or not valid:
        raise UnauthorizedError("Invalid email or password")
    return user


def issue_token(user: User) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user.id),
        "roles": list(user.roles),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=_ALGORITHM)


def decode_token(token: str) -> UUID:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired token") from exc
    subject = payload.get("sub")
    if not isinstance(subject, str):
        raise UnauthorizedError("Invalid or expired token")
    try:
        return UUID(subject)
    except ValueError as exc:
        raise UnauthorizedError("Invalid or expired token") from exc


def to_user_read(user: User) -> UserRead:
    return UserRead.model_validate(user)


async def list_marketing_contacts(db: AsyncSession) -> list[MarketingContact]:
    rows = await db.scalars(select(User).where(User.marketing_opt_in.is_(True)))
    return [MarketingContact(email=user.email, name=user.name, phone=user.phone) for user in rows]


async def upsert_operator(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    name: str | None,
) -> User:
    normalized = normalize_email(email)
    user = await get_user_by_email(db, normalized)
    roles = [Role.OPERATOR.value]
    if user is None:
        user = User(
            email=normalized,
            name=name,
            password_hash=hash_password(password),
            roles=roles,
        )
        db.add(user)
    else:
        user.password_hash = hash_password(password)
        if name is not None:
            user.name = name
        current = set(user.roles)
        current.add(Role.OPERATOR.value)
        user.roles = sorted(current)
    await db.flush()
    await db.refresh(user)
    return user


async def upsert_admin(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    name: str | None,
) -> User:
    normalized = normalize_email(email)
    user = await get_user_by_email(db, normalized)
    roles = [Role.ADMIN.value]
    if user is None:
        user = User(
            email=normalized,
            name=name,
            password_hash=hash_password(password),
            roles=roles,
        )
        db.add(user)
    else:
        user.password_hash = hash_password(password)
        if name is not None:
            user.name = name
        user.roles = roles
    await db.flush()
    await db.refresh(user)
    return user


async def create_account(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    name: str | None,
    role: Role,
) -> User:
    if role not in ASSIGNABLE_ROLES:
        detail: ErrorDetail = {"field": "role", "issue": "role cannot be assigned"}
        raise ValidationDomainError("Role cannot be assigned", details=[detail])
    normalized = normalize_email(email)
    if await get_user_by_email(db, normalized) is not None:
        raise ConflictError("An account with this email already exists")
    user = User(
        email=normalized,
        name=name,
        password_hash=hash_password(password),
        roles=[role.value],
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)
    return user
