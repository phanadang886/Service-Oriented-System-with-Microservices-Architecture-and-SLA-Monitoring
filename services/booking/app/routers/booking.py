"""Booking API routes.

Gateway forwards the path unchanged, so every route lives under /api/booking.
"""
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from services.booking.app.database import get_db
from services.booking.app.dependencies import booking_snapshot
from services.booking.app.events import enqueue
from services.booking.app.models import appointments
from services.common.auth import require_role
from services.common.errors import AppException
from services.common.schemas import CurrentUser

router = APIRouter(prefix="/api/booking", tags=["Booking"])
DB = Annotated[AsyncSession, Depends(get_db)]
User = Annotated[CurrentUser, Depends(require_role(["PATIENT", "DOCTOR"]))]


class AppointmentCreate(BaseModel):
    doctor_id: UUID
    slot_id: UUID
    note: str | None = Field(default=None, max_length=1000)


class AppointmentCancel(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


def public_appointment(row) -> dict:
    snapshot = row["snapshot"] or {}
    return {
        "id": row["id"], "doctor_id": row["doctor_id"],
        "slot": {"id": row["slot_id"], "start_time": snapshot.get("start_time")},
        "status": row["status"], "note": row["note"], "created_at": row["created_at"],
        "cancel_reason": row["cancel_reason"],
    }


def owner_id(user: CurrentUser) -> UUID:
    try:
        return UUID(user.id)
    except ValueError as exc:
        raise AppException(401, "Token không có định danh hợp lệ", "INVALID_TOKEN") from exc


def owned_appointment(appointment_id: UUID, user: CurrentUser):
    return (appointments.c.id == appointment_id, appointments.c.patient_id == owner_id(user))


def not_found() -> AppException:
    return AppException(404, "Không tìm thấy lịch hẹn", "APPOINTMENT_NOT_FOUND")


@router.get("/health")
def api_health() -> dict:
    """Smoke test through the gateway."""
    return {"status": "ok", "service": "booking"}


@router.post("/appointments", status_code=201)
async def create_appointment(body: AppointmentCreate, request: Request, user: User, db: DB):
    patient_id = owner_id(user)
    snapshot = await booking_snapshot(request, body.doctor_id, body.slot_id)
    try:
        async with db.begin():
            row = (await db.execute(insert(appointments).values(
                id=uuid4(), patient_id=patient_id, doctor_id=body.doctor_id,
                slot_id=body.slot_id, status="CONFIRMED", note=body.note, snapshot=snapshot,
            ).returning(appointments))).mappings().one()
            if datetime.fromisoformat(snapshot["start_time"]) <= datetime.now(timezone.utc):
                raise AppException(409, "Khung giờ đã qua", "SLOT_EXPIRED")
            await enqueue(db, row, "appointment.created", request.state.request_id)
    except IntegrityError as exc:
        original = exc.orig.__cause__ or exc.orig
        constraint = getattr(original, "constraint_name", None) or getattr(
            getattr(original, "diag", None), "constraint_name", None,
        )
        if constraint == "uniq_active_slot":
            raise AppException(409, "Khung giờ này đã có người đặt", "SLOT_TAKEN") from exc
        raise
    return public_appointment(row)


@router.get("/appointments/my")
async def my_appointments(
    user: User, db: DB, page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    status: Literal["PENDING", "CONFIRMED", "CANCELLED"] | None = None,
):
    filters = [appointments.c.patient_id == owner_id(user)]
    if status:
        filters.append(appointments.c.status == status)
    total = await db.scalar(select(func.count()).select_from(appointments).where(*filters))
    rows = (await db.execute(select(appointments).where(*filters).order_by(
        appointments.c.created_at.desc(), appointments.c.id,
    ).offset((page - 1) * limit).limit(limit))).mappings()
    return {"items": [public_appointment(row) for row in rows], "total": total, "page": page, "limit": limit}


@router.get("/appointments/{appointment_id}")
async def appointment_detail(appointment_id: UUID, user: User, db: DB):
    row = (await db.execute(select(appointments).where(*owned_appointment(appointment_id, user)))).mappings().one_or_none()
    if row is None:
        raise not_found()
    return public_appointment(row)


@router.patch("/appointments/{appointment_id}/cancel")
async def cancel_appointment(appointment_id: UUID, request: Request, user: User, db: DB, body: AppointmentCancel | None = None):
    criteria = owned_appointment(appointment_id, user)
    async with db.begin():
        existing = (await db.execute(select(appointments).where(*criteria))).mappings().one_or_none()
    if existing is None:
        raise not_found()
    if existing["status"] == "CANCELLED":
        raise AppException(409, "Lịch hẹn đã hủy", "ALREADY_CANCELLED")
    snapshot = existing["snapshot"]
    if snapshot is None:
        # Seeded and pre-migration records did not store contact or slot details.
        snapshot = dict.fromkeys(("start_time", "doctor_name", "department_name", "price", "doctor_user_id", "patient_name"))
        snapshot["patient_email"] = user.email

    async with db.begin():
        row = (await db.execute(update(appointments).where(
            *criteria, appointments.c.status != "CANCELLED",
        ).values(status="CANCELLED", snapshot=snapshot, cancel_reason=body.reason if body else None)
            .returning(appointments))).mappings().one_or_none()
        if row is None:
            # Concurrent cancellations cannot both win the conditional update.
            if await db.scalar(select(appointments.c.id).where(*criteria)) is None:
                raise not_found()
            raise AppException(409, "Lịch hẹn đã hủy", "ALREADY_CANCELLED")
        await enqueue(db, row, "appointment.cancelled", request.state.request_id)
    return public_appointment(row)
