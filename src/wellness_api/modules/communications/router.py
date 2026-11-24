from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.communications import service
from wellness_api.modules.communications.schemas import (
    EnquiryCreate,
    EnquiryCreated,
    NewsletterRequest,
    Subscribed,
)
from wellness_api.shared.db import get_db
from wellness_api.shared.pagination import DataResponse

router = APIRouter(tags=["communications"])


@router.post("/newsletter", status_code=201, response_model=DataResponse[Subscribed])
async def subscribe(
    payload: NewsletterRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[Subscribed]:
    return DataResponse(data=await service.subscribe(db, payload))


@router.post("/enquiries", status_code=201, response_model=DataResponse[EnquiryCreated])
async def create_enquiry(
    payload: EnquiryCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[EnquiryCreated]:
    return DataResponse(data=await service.create_enquiry(db, payload))
