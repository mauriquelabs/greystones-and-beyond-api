from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.memberships.models import Entitlement, Plan
from wellness_api.modules.memberships.schemas import (
    EntitlementInput,
    PlanCreate,
    PlanRead,
    PlanUpdate,
)
from wellness_api.shared.errors import ConflictError, NotFoundError


def _plan_read(plan: Plan) -> PlanRead:
    data = PlanRead.model_validate(plan)
    benefits = [str(item) for item in plan.benefit_copy]
    return data.model_copy(update={"benefit_copy": benefits})


async def _require_plan(db: AsyncSession, plan_id: UUID) -> Plan:
    plan = await db.scalar(select(Plan).where(Plan.id == plan_id))
    if plan is None:
        raise NotFoundError("Plan not found")
    return plan


def _replace_entitlements(plan: Plan, entitlements: list[EntitlementInput]) -> None:
    plan.entitlements.clear()
    for item in entitlements:
        plan.entitlements.append(Entitlement(code=item.code, description=item.description))


async def create_plan(db: AsyncSession, payload: PlanCreate) -> PlanRead:
    data = payload.model_dump(exclude={"entitlements"})
    plan = Plan(**data, status="draft")
    _replace_entitlements(plan, payload.entitlements)
    db.add(plan)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Plan code is already in use") from exc
    return _plan_read(await _require_plan(db, plan.id))


async def list_plans(db: AsyncSession, *, published_only: bool) -> list[PlanRead]:
    stmt = select(Plan).order_by(Plan.code.asc())
    if published_only:
        stmt = stmt.where(Plan.status == "published")
    rows = await db.scalars(stmt)
    return [_plan_read(row) for row in rows]


async def get_plan(db: AsyncSession, plan_id: UUID) -> PlanRead:
    return _plan_read(await _require_plan(db, plan_id))


async def update_plan(db: AsyncSession, plan_id: UUID, payload: PlanUpdate) -> PlanRead:
    plan = await _require_plan(db, plan_id)
    changes = payload.model_dump(exclude_unset=True)
    entitlements = changes.pop("entitlements", None)
    for key, value in changes.items():
        setattr(plan, key, value)
    if entitlements is not None:
        plan.entitlements.clear()
        await db.flush()
        for item in entitlements:
            plan.entitlements.append(
                Entitlement(code=str(item["code"]), description=str(item["description"]))
            )
    await db.flush()
    return _plan_read(await _require_plan(db, plan.id))


async def delete_plan(db: AsyncSession, plan_id: UUID) -> None:
    plan = await _require_plan(db, plan_id)
    await db.delete(plan)
    await db.flush()


async def publish_plan(db: AsyncSession, plan_id: UUID) -> PlanRead:
    plan = await _require_plan(db, plan_id)
    plan.status = "published"
    if plan.published_at is None:
        plan.published_at = datetime.now(UTC)
    await db.flush()
    return _plan_read(plan)


async def unpublish_plan(db: AsyncSession, plan_id: UUID) -> PlanRead:
    plan = await _require_plan(db, plan_id)
    plan.status = "draft"
    await db.flush()
    return _plan_read(plan)
