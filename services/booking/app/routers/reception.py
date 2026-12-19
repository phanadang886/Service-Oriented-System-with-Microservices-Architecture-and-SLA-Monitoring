"""Branch-scoped reception for the current clinic day."""
import os
from datetime import datetime, time, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import func, select, update

from services.booking.app.dependencies import upstream
from services.booking.app.models import appointments
from services.booking.app.routers.booking import CLINIC_TZ, DB, not_found, owner_id
from services.common.auth import require_role
from services.common.errors import AppException
from services.common.schemas import CurrentUser, PaginationResponse

router = APIRouter(prefix="/api/booking/reception", tags=["Reception"])
Receptionist = Annotated[CurrentUser, Depends(require_role(["RECEPTIONIST", "ADMIN"]))]


class StaffAccount(BaseModel):
    id: UUID
    role: str
    branch_id: UUID | None


class ReceptionAppointment(BaseModel):
    id: UUID
    branch_id: UUID
    scheduled_at: AwareDatetime
    checked_in_at: AwareDatetime | None
    doctor_name: str | None
    patient_name: str | None


def clinic_day(now: datetime) -> tuple[datetime, datetime]:
    start = datetime.combine(now.astimezone(CLINIC_TZ).date(), time.min, CLINIC_TZ)
    return start, start + timedelta(days=1)


async def staff_branch(request: Request, user: CurrentUser) -> UUID | None:
    account = await upstream(
        request, os.getenv("AUTH_INTERNAL_URL", "http://auth-service:8001").rstrip("/"),
        "/api/auth/me", StaffAccount, auth=True,
    )
    if account.id != owner_id(user) or account.role not in ("RECEPTIONIST", "ADMIN"):
        raise AppException(403, "Tài khoản chưa được phân công tiếp đón", "FORBIDDEN")
    return account.branch_id if account.role == "RECEPTIONIST" else None


def reception_view(row) -> ReceptionAppointment:
    snapshot = row["snapshot"] or {}
    return ReceptionAppointment(
        id=row["id"], branch_id=row["branch_id"], scheduled_at=row["scheduled_at"],
        checked_in_at=row["checked_in_at"], doctor_name=snapshot.get("doctor_name"),
        patient_name=snapshot.get("patient_name"),
    )


@router.get("/appointments", response_model=PaginationResponse[ReceptionAppointment])
async def reception_appointments(
    request: Request, response: Response, user: Receptionist, db: DB,
    status: Literal["EXPECTED", "CHECKED_IN"] | None = None,
    page: int = Query(1, ge=1, le=10000), limit: int = Query(20, ge=1, le=100),
):
    response.headers["Cache-Control"] = "no-store"
    branch = await staff_branch(request, user)
    start, end = clinic_day(datetime.now(timezone.utc))
    filters = [appointments.c.status == "CONFIRMED", appointments.c.scheduled_at >= start,
               appointments.c.scheduled_at < end]
    if branch is not None:
        filters.append(appointments.c.branch_id == branch)
    if status == "EXPECTED":
        filters.append(appointments.c.checked_in_at.is_(None))
    elif status == "CHECKED_IN":
        filters.append(appointments.c.checked_in_at.is_not(None))
    total = await db.scalar(select(func.count()).select_from(appointments).where(*filters))
    rows = (await db.execute(select(appointments).where(*filters).order_by(
        appointments.c.scheduled_at, appointments.c.id,
    ).offset((page - 1) * limit).limit(limit))).mappings()
    return {"items": [reception_view(row) for row in rows], "total": total, "page": page, "limit": limit}


@router.put("/appointments/{appointment_id}/check-in", response_model=ReceptionAppointment)
async def check_in(appointment_id: UUID, request: Request, response: Response, user: Receptionist, db: DB):
    response.headers["Cache-Control"] = "no-store"
    branch = await staff_branch(request, user)
    criteria = [appointments.c.id == appointment_id]
    if branch is not None:
        criteria.append(appointments.c.branch_id == branch)
    async with db.begin():
        row = (await db.execute(select(appointments).where(*criteria).with_for_update())).mappings().one_or_none()
        if row is None:
            raise not_found()
        if row["checked_in_at"] is not None:
            return reception_view(row)
        now = datetime.now(timezone.utc)
        start, end = clinic_day(now)
        scheduled = row["scheduled_at"]
        if row["status"] != "CONFIRMED" or scheduled is None or not start <= scheduled < end:
            raise AppException(409, "Chỉ tiếp đón lịch đã xác nhận trong ngày", "CHECK_IN_NOT_ELIGIBLE")
        updated = (await db.execute(update(appointments).where(*criteria).values(
            checked_in_at=now, checked_in_by=owner_id(user),
        ).returning(appointments))).mappings().one()
    return reception_view(updated)
