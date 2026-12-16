from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from services.booking.app.models import appointments, ratings, reviews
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


class ReviewWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    department_id: UUID
    doctor_id: UUID | None = None
    score: int = Field(strict=True, ge=1, le=5)
    review: str = Field(default="", max_length=2000)


class ReviewView(BaseModel):
    id: UUID
    department_id: UUID
    doctor_id: UUID | None
    score: int
    review: str
    created_at: datetime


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


@router.post("/reviews", response_model=ReviewView, status_code=201)
async def create_review(body: ReviewWrite, user: Patient, db: DB):
    review_id = uuid4()
    await db.execute(insert(reviews).values(
        id=review_id,
        patient_id=user.id,
        department_id=body.department_id,
        doctor_id=body.doctor_id,
        score=body.score,
        review=body.review,
    ))
    await db.commit()
    row = (await db.execute(select(reviews).where(reviews.c.id == review_id))).mappings().one()
    return ReviewView(**row)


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
    legacy_average, legacy_count = (await db.execute(select(func.avg(ratings.c.score), func.count())
        .select_from(ratings.join(appointments)).where(
            ratings.c.doctor_id == doctor_id, appointments.c.status == "CONFIRMED",
        ))).one()
    review_average, review_count = (await db.execute(select(func.avg(reviews.c.score), func.count())
        .where(reviews.c.doctor_id == doctor_id))).one()
    total_count = int(legacy_count or 0) + int(review_count or 0)
    if not total_count:
        return RatingSummary(average=None, count=0)
    total_score = float(legacy_average or 0) * int(legacy_count or 0) + float(review_average or 0) * int(review_count or 0)
    return RatingSummary(average=round(total_score / total_count, 1), count=total_count)
