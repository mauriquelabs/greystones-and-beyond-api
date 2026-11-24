from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.memberships import service
from wellness_api.modules.memberships.schemas import PlanRead
from wellness_api.shared.db import get_db
from wellness_api.shared.pagination import DataResponse

router = APIRouter(tags=["memberships"])


@router.get("/plans", response_model=DataResponse[list[PlanRead]])
async def list_plans(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[list[PlanRead]]:
    return DataResponse(data=await service.list_plans(db, published_only=True))
