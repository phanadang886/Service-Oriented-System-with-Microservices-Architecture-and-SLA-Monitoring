from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from services.booking.app.models import appointments, ratings
from services.booking.app.routers.booking import DB, not_found, owned_appointment
from services.common.auth import require_role
from services.common.errors import AppException
from services.common.schemas import CurrentUser

router = APIRouter(prefix="/api/booking", tags=["Appointment ratings"])
Patient = Annotated[CurrentUser, Depends(require_role(["PATIENT"], complete_profile=True))]


class RatingWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    score: int = Field(strict=True, ge=1, le=5)


class RatingView(BaseModel):
    score: int | None


class RatingSummary(BaseModel):
    average: float | None
    count: int


def visit_has_ended(snapshot: dict | None) -> bool:
    data = snapshot or {}
    value = data.get("end_time") or data.get("start_time")
    if not isinstance(value, str):
        return False
    try:
        when = datetime.fromisoformat(value)
    except ValueError:
        return False
    return when.tzinfo is not None and when <= datetime.now(timezone.utc)


@router.get("/appointments/{appointment_id}/rating", response_model=RatingView)
async def get_rating(appointment_id: UUID, user: Patient, db: DB):
    row = (await db.execute(
        select(ratings.c.score).select_from(appointments.outerjoin(ratings))
        .where(*owned_appointment(appointment_id, user))
    )).one_or_none()
    if row is None:
        raise not_found()
    return RatingView(score=row.score)


@router.put("/appointments/{appointment_id}/rating", response_model=RatingView)
async def put_rating(appointment_id: UUID, body: RatingWrite, user: Patient, db: DB):
    async with db.begin():
        visit = (await db.execute(select(appointments).where(
            *owned_appointment(appointment_id, user),
        ).with_for_update())).mappings().one_or_none()
        if visit is None:
            raise not_found()
        existing = await db.scalar(select(ratings.c.score).where(ratings.c.appointment_id == appointment_id))
        if existing is not None:
            if existing != body.score:
                raise AppException(409, "Lịch này đã được đánh giá", "RATING_ALREADY_SUBMITTED")
            return RatingView(score=existing)
        if visit["status"] != "CONFIRMED" or not visit_has_ended(visit["snapshot"]):
            raise AppException(409, "Lịch hẹn chưa đủ điều kiện đánh giá", "RATING_NOT_ELIGIBLE")
        await db.execute(insert(ratings).values(
            appointment_id=appointment_id, doctor_id=visit["doctor_id"], score=body.score,
        ))
    return RatingView(score=body.score)


@router.get("/doctors/{doctor_id}/ratings", response_model=RatingSummary)
async def rating_summary(doctor_id: UUID, db: DB):
    # Ignore cancelled visits even if a legacy API caller cancels after rating.
    average, count = (await db.execute(select(func.avg(ratings.c.score), func.count())
        .select_from(ratings.join(appointments)).where(
            ratings.c.doctor_id == doctor_id, appointments.c.status == "CONFIRMED",
        ))).one()
    return RatingSummary(average=round(float(average), 1) if average is not None else None, count=count)
