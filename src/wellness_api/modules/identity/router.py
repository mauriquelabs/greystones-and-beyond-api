from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.identity import service
from wellness_api.modules.identity.models import User
from wellness_api.modules.identity.roles import MANAGE_ACCOUNTS, PUBLISH, has_privilege
from wellness_api.modules.identity.schemas import LoginRequest, TokenData, UserRead
from wellness_api.shared.db import get_db
from wellness_api.shared.errors import ForbiddenError, UnauthorizedError
from wellness_api.shared.pagination import DataResponse

router = APIRouter(tags=["identity"])
_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication required")
    user_id = service.decode_token(credentials.credentials)
    return await service.get_user(db, user_id)


async def require_operator(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    if not has_privilege(user.roles, PUBLISH):
        raise ForbiddenError("Publishing access required")
    return user


async def require_admin(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    if not has_privilege(user.roles, MANAGE_ACCOUNTS):
        raise ForbiddenError("Account management required")
    return user


@router.post("/auth/login", response_model=DataResponse[TokenData])
async def login(
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[TokenData]:
    user = await service.authenticate(db, payload.email, payload.password)
    token = TokenData(access_token=service.issue_token(user), user=service.to_user_read(user))
    return DataResponse(data=token)


@router.get("/me", response_model=DataResponse[UserRead])
async def me(
    user: Annotated[User, Depends(get_current_user)],
) -> DataResponse[UserRead]:
    return DataResponse(data=service.to_user_read(user))
