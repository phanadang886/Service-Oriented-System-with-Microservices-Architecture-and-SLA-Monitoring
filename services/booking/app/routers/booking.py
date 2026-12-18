"""Booking API routes.

Gateway forwards the path unchanged, so every route lives under /api/booking.
"""
import random
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import func, insert, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from services.booking.app.database import get_db
from services.booking.app.dependencies import (
    booking_snapshot, doctor_schedule_slots, patient_account, periodic_catalog_slots,
)
from services.booking.app.events import enqueue
from services.booking.app.models import appointments
from services.common.auth import require_role
from services.common.errors import AppException
from services.common.schemas import CurrentUser, PaginationResponse

router = APIRouter(prefix="/api/booking", tags=["Booking"])
DB = Annotated[AsyncSession, Depends(get_db)]
User = Annotated[CurrentUser, Depends(require_role(["PATIENT", "DOCTOR", "ADMIN", "RECEPTIONIST"], complete_profile=True))]
Doctor = Annotated[CurrentUser, Depends(require_role(["DOCTOR"], complete_profile=True))]
Admin = Annotated[CurrentUser, Depends(require_role(["ADMIN", "RECEPTIONIST"]))]
Patient = Annotated[CurrentUser, Depends(require_role(["PATIENT"], complete_profile=True))]
Staff = Annotated[CurrentUser, Depends(require_role(["ADMIN", "RECEPTIONIST"], complete_profile=True))]
PeriodicActor = Annotated[CurrentUser, Depends(require_role(["PATIENT", "ADMIN", "RECEPTIONIST"], complete_profile=True))]
CLINIC_TZ = timezone(timedelta(hours=7))
REQUESTED_SLOT_CAPACITY = 3


class AppointmentCreate(BaseModel):
    doctor_id: UUID
    slot_id: UUID
    note: str | None = Field(default=None, max_length=1000)
    patient_id: UUID | None = None


class AppointmentCancel(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class AdminReschedule(BaseModel):
    doctor_id: UUID
    slot_id: UUID


class PeriodicCreate(BaseModel):
    start_time: AwareDatetime
    branch_id: UUID | None = None
    department_id: UUID | None = None
    patient_id: UUID | None = None


class SlotCapacity(BaseModel):
    slot_id: UUID
    confirmed_count: int
    remaining: int
    is_full: bool


class ScheduledSlot(BaseModel):
    id: UUID
    start_time: datetime


class ScheduledAppointment(BaseModel):
    id: UUID
    slot: ScheduledSlot
    status: Literal["CONFIRMED"] = "CONFIRMED"
    patient_name: str | None
    note: str | None


class ScheduleDay(BaseModel):
    date: date
    appointments: list[ScheduledAppointment]


def public_appointment(row) -> dict:
    snapshot = row["snapshot"] or {}
    return {
        "id": row["id"], "doctor_id": row["doctor_id"],
        "doctor_name": snapshot.get("doctor_name"),
        "department_name": snapshot.get("department_name"),
        "price": snapshot.get("price"),
        "slot": {"id": row["slot_id"], "start_time": snapshot.get("start_time"), "end_time": snapshot.get("end_time")},
        "status": row["status"], "note": row["note"], "created_at": row["created_at"],
        "appointment_type": row["appointment_type"],
        "cancel_reason": row["cancel_reason"],
        "branch": {"id": row["branch_id"], "name": snapshot.get("branch_name")} if row["branch_id"] else None,
        "checked_in_at": row["checked_in_at"],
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


@router.get("/slots/capacity", response_model=list[SlotCapacity])
async def slot_capacity(
    db: DB,
    slot_ids: list[UUID] = Query(alias="slot_id", min_length=1, max_length=100),
) -> list[SlotCapacity]:
    """Return remaining requested-consultation places for published slots."""
    counts = (await db.execute(
        select(appointments.c.slot_id, func.count().label("confirmed_count"))
        .where(
            appointments.c.slot_id.in_(slot_ids),
            appointments.c.status == "CONFIRMED",
        )
        .group_by(appointments.c.slot_id)
    )).all()
    by_slot = {row.slot_id: int(row.confirmed_count) for row in counts}
    return [
        SlotCapacity(
            slot_id=slot_id,
            confirmed_count=by_slot.get(slot_id, 0),
            remaining=max(0, REQUESTED_SLOT_CAPACITY - by_slot.get(slot_id, 0)),
            is_full=by_slot.get(slot_id, 0) >= REQUESTED_SLOT_CAPACITY,
        )
        for slot_id in slot_ids
    ]


@router.get("/doctors/{doctor_id}/schedule", response_model=PaginationResponse[ScheduleDay])
async def doctor_schedule(
    doctor_id: UUID, request: Request, user: Doctor, db: DB,
    date_from: date | None = None, days: int = Query(default=7, ge=1, le=31),
    page: int = Query(default=1, ge=1), limit: int = Query(default=20, ge=1, le=100),
) -> PaginationResponse[ScheduleDay]:
    start_day = date_from or datetime.now(CLINIC_TZ).date()
    if start_day == date.min or start_day > date.max - timedelta(days=days):
        raise AppException(422, "Khoảng ngày vượt quá giới hạn", "VALIDATION_ERROR")
    start = datetime.combine(start_day, time.min, CLINIC_TZ)
    end = start + timedelta(days=days)
    user_id = owner_id(user)
    confirmed = (
        appointments.c.doctor_id == doctor_id,
        appointments.c.status == "CONFIRMED",
    )
    offset = (page - 1) * limit
    total = 0
    page_slots = []
    cursor = None
    while True:
        batch = await doctor_schedule_slots(request, doctor_id, user_id, start, end, cursor)
        if batch.slots:
            # Release the connection before the next HTTP request to Catalog.
            async with db.begin():
                booked = set(await db.scalars(select(appointments.c.slot_id).where(
                    *confirmed, appointments.c.slot_id.in_([slot.slot_id for slot in batch.slots]),
                )))
            for slot in batch.slots:
                if slot.slot_id in booked:
                    if offset <= total < offset + limit:
                        page_slots.append(slot)
                    total += 1
        if not batch.has_more:
            break
        cursor = batch.slots[-1]

    grouped: dict[date, list[ScheduledAppointment]] = defaultdict(list)
    if page_slots:
        rows = (await db.execute(select(appointments).where(
            *confirmed, appointments.c.slot_id.in_([slot.slot_id for slot in page_slots]),
        ))).mappings()
        by_slot = defaultdict(list)
        for row in rows:
            by_slot[row["slot_id"]].append(row)
    else:
        by_slot = {}
    for slot in page_slots:
        for row in by_slot.get(slot.slot_id, []):
            grouped[slot.start_time.astimezone(CLINIC_TZ).date()].append(ScheduledAppointment(
                id=row["id"], slot=ScheduledSlot(id=slot.slot_id, start_time=slot.start_time),
                patient_name=(row["snapshot"] or {}).get("patient_name"), note=row["note"],
            ))
    return PaginationResponse(
        items=[ScheduleDay(date=day, appointments=entries) for day, entries in grouped.items()],
        total=total, page=page, limit=limit,
    )


@router.post("/appointments", status_code=201)
async def create_appointment(body: AppointmentCreate, request: Request, user: User, db: DB):
    patient_id = owner_id(user)
    snapshot = await booking_snapshot(request, body.doctor_id, body.slot_id)
    if user.role in ("ADMIN", "RECEPTIONIST"):
        if body.patient_id is None:
            raise AppException(422, "Chọn bệnh nhân cần đặt lịch hộ", "PATIENT_REQUIRED")
        account = await patient_account(request, body.patient_id)
        if account.role != "PATIENT":
            raise AppException(404, "Không tìm thấy bệnh nhân", "PATIENT_NOT_FOUND")
        patient_id = account.id
        snapshot["patient_name"] = account.full_name
        snapshot["patient_email"] = account.email
    elif body.patient_id is not None:
        raise AppException(403, "Chỉ quản trị viên được đặt lịch hộ", "FORBIDDEN")
    try:
        async with db.begin():
            # Serialize bookings for the same slot. Counting existing rows alone
            # would allow concurrent requests to all observe fewer than 3 seats.
            await db.execute(text(
                "SELECT pg_advisory_xact_lock(hashtextextended(:slot_id, 0))"
            ), {"slot_id": str(body.slot_id)})
            confirmed_count = await db.scalar(select(func.count()).select_from(appointments).where(
                appointments.c.slot_id == body.slot_id,
                appointments.c.status == "CONFIRMED",
            ))
            periodic_count = await db.scalar(select(func.count()).select_from(appointments).where(
                appointments.c.slot_id == body.slot_id,
                appointments.c.status == "CONFIRMED",
                appointments.c.appointment_type == "PERIODIC",
            ))
            if periodic_count:
                raise AppException(409, "Khung giờ đã dành cho khám định kỳ", "SLOT_UNAVAILABLE")
            if confirmed_count >= REQUESTED_SLOT_CAPACITY:
                raise AppException(
                    409,
                    "Khung giờ này đã đủ 3 bệnh nhân khám theo yêu cầu",
                    "SLOT_FULL",
                )
            row = (await db.execute(insert(appointments).values(
                id=uuid4(), patient_id=patient_id, doctor_id=body.doctor_id,
                slot_id=body.slot_id, status="CONFIRMED", note=body.note, snapshot=snapshot,
                branch_id=UUID(snapshot["branch_id"]),
                scheduled_at=datetime.fromisoformat(snapshot["start_time"]),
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
            # Backward-compatible response while an older replica is finishing
            # its migration; new replicas use the explicit capacity check above.
            raise AppException(409, "Khung giờ này đã đủ 3 bệnh nhân khám theo yêu cầu", "SLOT_FULL") from exc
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
    if existing["checked_in_at"] is not None:
        raise AppException(409, "Không thể hủy lịch đã tiếp đón", "ALREADY_CHECKED_IN")
    snapshot = existing["snapshot"]
    if snapshot is None:
        # Seeded and pre-migration records did not store contact or slot details.
        snapshot = dict.fromkeys(("start_time", "doctor_name", "department_name", "price", "doctor_user_id", "patient_name"))
        snapshot["patient_email"] = user.email

    async with db.begin():
        row = (await db.execute(update(appointments).where(
            *criteria, appointments.c.status != "CANCELLED", appointments.c.checked_in_at.is_(None),
        ).values(status="CANCELLED", snapshot=snapshot, cancel_reason=body.reason if body else None)
            .returning(appointments))).mappings().one_or_none()
        if row is None:
            # Concurrent cancellations cannot both win the conditional update.
            current = (await db.execute(select(appointments.c.checked_in_at).where(*criteria))).one_or_none()
            if current is None:
                raise not_found()
            if current.checked_in_at is not None:
                raise AppException(409, "Không thể hủy lịch đã tiếp đón", "ALREADY_CHECKED_IN")
            raise AppException(409, "Lịch hẹn đã hủy", "ALREADY_CANCELLED")
        await enqueue(db, row, "appointment.cancelled", request.state.request_id)
    return public_appointment(row)


@router.get("/admin/appointments")
async def admin_appointments(
    user: Admin,
    db: DB,
    patient_id: UUID | None = None,
    status: Literal["PENDING", "CONFIRMED", "CANCELLED"] | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
):
    filters = []
    if patient_id is not None:
        filters.append(appointments.c.patient_id == patient_id)
    if status:
        filters.append(appointments.c.status == status)
    total = await db.scalar(select(func.count()).select_from(appointments).where(*filters))
    rows = (await db.execute(select(appointments).where(*filters).order_by(
        appointments.c.scheduled_at.desc().nullslast(),
        appointments.c.created_at.desc(), appointments.c.id,
    ).offset((page - 1) * limit).limit(limit))).mappings()
    return {"items": [public_appointment(row) for row in rows], "total": total or 0, "page": page, "limit": limit}


@router.patch("/admin/appointments/{appointment_id}/cancel")
async def admin_cancel_appointment(
    appointment_id: UUID, request: Request, user: Admin, db: DB, body: AppointmentCancel | None = None,
):
    criteria = (appointments.c.id == appointment_id,)
    async with db.begin():
        existing = (await db.execute(select(appointments).where(*criteria))).mappings().one_or_none()
    if existing is None:
        raise not_found()
    if existing["status"] == "CANCELLED":
        raise AppException(409, "Lịch hẹn đã hủy", "ALREADY_CANCELLED")
    if existing["checked_in_at"] is not None:
        raise AppException(409, "Không thể hủy lịch đã tiếp đón", "ALREADY_CHECKED_IN")
    snapshot = existing["snapshot"] or dict.fromkeys(
        ("start_time", "doctor_name", "department_name", "price", "doctor_user_id", "patient_name", "patient_email")
    )
    async with db.begin():
        row = (await db.execute(update(appointments).where(
            *criteria, appointments.c.status != "CANCELLED", appointments.c.checked_in_at.is_(None),
        ).values(status="CANCELLED", snapshot=snapshot, cancel_reason=body.reason if body else None)
            .returning(appointments))).mappings().one_or_none()
        if row is None:
            current = (await db.execute(select(appointments.c.checked_in_at).where(*criteria))).one_or_none()
            if current is None:
                raise not_found()
            if current.checked_in_at is not None:
                raise AppException(409, "Không thể hủy lịch đã tiếp nhận", "ALREADY_CHECKED_IN")
            raise AppException(409, "Lịch hẹn đã hủy", "ALREADY_CANCELLED")
        await enqueue(db, row, "appointment.cancelled", request.state.request_id)
    return public_appointment(row)
@router.get("/periodic/slots")
async def periodic_availability(
    request: Request,
    user: PeriodicActor,
    db: DB,
    clinic_date: date = Query(alias="date"),
    branch_id: UUID | None = None,
    department_id: UUID | None = None,
):
    clinic_tz = timezone(timedelta(hours=7))
    today = datetime.now(clinic_tz).date()
    if not today <= clinic_date <= today + timedelta(days=14):
        raise AppException(422, "Chỉ xem khung giờ trong 14 ngày tới", "DATE_OUT_OF_RANGE")
    catalog = await periodic_catalog_slots(request, clinic_date, branch_id, department_id)
    slot_ids = [slot.slot_id for slot in catalog.slots]
    confirmed = set()
    if slot_ids:
        confirmed = set(await db.scalars(select(appointments.c.slot_id).where(
            appointments.c.slot_id.in_(slot_ids),
            appointments.c.status == "CONFIRMED",
        )))
    available_by_time: dict[datetime, list] = defaultdict(list)
    for slot in catalog.slots:
        if slot.slot_id not in confirmed:
            available_by_time[slot.start_time].append(slot)
    now = datetime.now(timezone.utc)
    doctor_ids = {slot.doctor_id for slots in available_by_time.values() for slot in slots}
    loads = {}
    if doctor_ids:
        loads = dict((await db.execute(select(
            appointments.c.doctor_id, func.count(),
        ).where(
            appointments.c.doctor_id.in_(doctor_ids),
            appointments.c.status == "CONFIRMED",
            appointments.c.scheduled_at >= now,
            appointments.c.scheduled_at < now + timedelta(days=14),
        ).group_by(appointments.c.doctor_id))).all())
    return {"items": [
        {
            "start_time": start_time,
            "available": len(slots),
            "suggested_doctor_id": min(slots, key=lambda slot: loads.get(slot.doctor_id, 0)).doctor_id,
            "suggested_doctor_name": min(slots, key=lambda slot: loads.get(slot.doctor_id, 0)).doctor_name,
            "suggested_department_name": min(slots, key=lambda slot: loads.get(slot.doctor_id, 0)).department_name,
        }
        for start_time, slots in sorted(available_by_time.items())
    ]}


@router.post("/periodic/appointments", status_code=201)
async def create_periodic_appointment(
    body: PeriodicCreate, request: Request, user: PeriodicActor, db: DB,
):
    if user.role == "PATIENT" and body.department_id is None:
        raise AppException(422, "Vui lòng chọn chuyên khoa", "DEPARTMENT_REQUIRED")
    clinic_tz = timezone(timedelta(hours=7))
    day = body.start_time.astimezone(clinic_tz).date()
    catalog = await periodic_catalog_slots(request, day, body.branch_id, body.department_id)
    candidates = [slot for slot in catalog.slots if slot.start_time == body.start_time]
    if not candidates:
        raise AppException(409, "Khung giờ định kỳ không còn trống", "PERIODIC_SLOT_UNAVAILABLE")
    random.shuffle(candidates)
    now = datetime.now(timezone.utc)
    loads = dict((await db.execute(
        select(appointments.c.doctor_id, func.count()).where(
            appointments.c.doctor_id.in_([slot.doctor_id for slot in candidates]),
            appointments.c.status == "CONFIRMED",
            appointments.c.scheduled_at >= now,
            appointments.c.scheduled_at < now + timedelta(days=14),
        ).group_by(appointments.c.doctor_id)
    )).all())
    # Random order breaks ties; the stable sort prefers the least busy doctor.
    candidates.sort(key=lambda slot: loads.get(slot.doctor_id, 0))
    await db.rollback()
    patient_id = owner_id(user)
    patient_name = None
    patient_email = None
    if user.role in ("ADMIN", "RECEPTIONIST"):
        if body.patient_id is None:
            raise AppException(422, "Chọn bệnh nhân cần đặt lịch hộ", "PATIENT_REQUIRED")
        account = await patient_account(request, body.patient_id)
        if account.role != "PATIENT":
            raise AppException(404, "Không tìm thấy bệnh nhân", "PATIENT_NOT_FOUND")
        patient_id = account.id
        patient_name = account.full_name
        patient_email = account.email
    elif body.patient_id is not None:
        raise AppException(403, "Chỉ quản trị viên được đặt lịch hộ", "FORBIDDEN")
    for candidate in candidates:
        snapshot = await booking_snapshot(request, candidate.doctor_id, candidate.slot_id)
        if patient_name is not None:
            snapshot["patient_name"] = patient_name
            snapshot["patient_email"] = patient_email
        try:
            async with db.begin():
                await db.execute(text(
                    "SELECT pg_advisory_xact_lock(hashtextextended(:slot_id, 0))"
                ), {"slot_id": str(candidate.slot_id)})
                taken = await db.scalar(select(func.count()).select_from(appointments).where(
                    appointments.c.slot_id == candidate.slot_id,
                    appointments.c.status == "CONFIRMED",
                ))
                if taken:
                    continue
                row = (await db.execute(insert(appointments).values(
                    id=uuid4(), patient_id=patient_id, doctor_id=candidate.doctor_id,
                    slot_id=candidate.slot_id, status="CONFIRMED", note="Khám sức khỏe định kỳ",
                    snapshot=snapshot, branch_id=UUID(snapshot["branch_id"]),
                    scheduled_at=datetime.fromisoformat(snapshot["start_time"]),
                    appointment_type="PERIODIC",
                ).returning(appointments))).mappings().one()
                await enqueue(db, row, "appointment.created", request.state.request_id)
        except IntegrityError:
            continue
        return public_appointment(row)
    raise AppException(409, "Khung giờ vừa hết chỗ, chọn giờ khác", "PERIODIC_SLOT_UNAVAILABLE")


async def _reschedule_patient_appointment(
    appointment_id: UUID, body: AdminReschedule, request: Request,
    patient_id: UUID, db: DB,
):
    criteria = [appointments.c.id == appointment_id, appointments.c.patient_id == patient_id]
    async with db.begin():
        existing = (await db.execute(
            select(appointments).where(*criteria).with_for_update()
        )).mappings().one_or_none()
    if existing is None:
        raise not_found()
    if existing["status"] == "CANCELLED":
        raise AppException(409, "Lá»‹ch háº¹n Ä‘Ã£ há»§y", "ALREADY_CANCELLED")
    if existing["checked_in_at"] is not None:
        raise AppException(409, "KhÃ´ng thá»ƒ Ä‘á»•i lá»‹ch Ä‘Ã£ tiáº¿p Ä‘Ã³n", "ALREADY_CHECKED_IN")

    snapshot = await booking_snapshot(request, body.doctor_id, body.slot_id)
    previous = existing["snapshot"] or {}
    snapshot["patient_name"] = previous.get("patient_name") or snapshot.get("patient_name") or "Bá»‡nh nhÃ¢n"
    snapshot["patient_email"] = previous.get("patient_email") or snapshot.get("patient_email")
    try:
        async with db.begin():
            current = (await db.execute(
                select(appointments).where(*criteria).with_for_update()
            )).mappings().one_or_none()
            if current is None:
                raise not_found()
            if current["status"] == "CANCELLED":
                raise AppException(409, "Lá»‹ch háº¹n Ä‘Ã£ há»§y", "ALREADY_CANCELLED")
            if current["checked_in_at"] is not None:
                raise AppException(409, "KhÃ´ng thá»ƒ Ä‘á»•i lá»‹ch Ä‘ã tiáº¿p Ä‘Ã³n", "ALREADY_CHECKED_IN")
            await db.execute(text(
                "SELECT pg_advisory_xact_lock(hashtextextended(:slot_id, 0))"
            ), {"slot_id": str(body.slot_id)})
            confirmed_count = await db.scalar(select(func.count()).select_from(appointments).where(
                appointments.c.slot_id == body.slot_id,
                appointments.c.status == "CONFIRMED",
                appointments.c.id != appointment_id,
            ))
            if current["appointment_type"] == "PERIODIC":
                if confirmed_count:
                    raise AppException(409, "Khung giá» Ä‘Ã£ cÃ³ lá»‹ch khÃ¡c", "SLOT_UNAVAILABLE")
            else:
                periodic = await db.scalar(select(func.count()).select_from(appointments).where(
                    appointments.c.slot_id == body.slot_id,
                    appointments.c.status == "CONFIRMED",
                    appointments.c.appointment_type == "PERIODIC",
                    appointments.c.id != appointment_id,
                ))
                if periodic:
                    raise AppException(409, "Khung giá» Ä‘Ã£ dÃ nh cho khÃ¡m Ä‘á»‹nh ká»³", "SLOT_UNAVAILABLE")
                if confirmed_count >= REQUESTED_SLOT_CAPACITY:
                    raise AppException(
                        409, "Khung giá» nÃ y Ä‘Ã£ Ä‘á»§ 3 bá»‡nh nhÃ¢n khÃ¡m theo yÃªu cáº§u", "SLOT_FULL",
                    )
            row = (await db.execute(update(appointments).where(
                *criteria, appointments.c.status == "CONFIRMED", appointments.c.checked_in_at.is_(None),
            ).values(
                doctor_id=body.doctor_id, slot_id=body.slot_id, snapshot=snapshot,
                branch_id=UUID(snapshot["branch_id"]),
                scheduled_at=datetime.fromisoformat(snapshot["start_time"]),
            ).returning(appointments))).mappings().one_or_none()
            if row is None:
                raise AppException(409, "KhÃ´ng thá»ƒ Ä‘á»•i lá»‹ch do lá»‹ch Ä‘Ã£ Ä‘Æ°á»£c cáº­p nháº­t", "RESCHEDULE_CONFLICT")
            await enqueue(db, row, "appointment.rescheduled", request.state.request_id)
    except IntegrityError as exc:
        original = exc.orig.__cause__ or exc.orig
        constraint = getattr(original, "constraint_name", None)
        if constraint == "uniq_active_slot":
            raise AppException(409, "Khung giá» nÃ y Ä‘Ã£ Ä‘á»§ 3 bá»‡nh nhÃ¢n khÃ¡m theo yÃªu cáº§u", "SLOT_FULL") from exc
        raise
    return public_appointment(row)


@router.patch("/appointments/{appointment_id}/reschedule")
async def reschedule_my_appointment(
    appointment_id: UUID, body: AdminReschedule, request: Request, user: Patient, db: DB,
):
    return await _reschedule_patient_appointment(appointment_id, body, request, owner_id(user), db)


@router.patch("/admin/appointments/{appointment_id}/reschedule")
async def admin_reschedule_appointment(
    appointment_id: UUID, body: AdminReschedule, request: Request, user: Admin, db: DB,
):
    criteria = (appointments.c.id == appointment_id,)
    async with db.begin():
        existing = (await db.execute(select(appointments).where(*criteria))).mappings().one_or_none()
    if existing is None:
        raise not_found()
    if existing["status"] == "CANCELLED":
        raise AppException(409, "Lịch hẹn đã hủy", "ALREADY_CANCELLED")
    if existing["checked_in_at"] is not None:
        raise AppException(409, "Không thể đổi lịch đã tiếp đón", "ALREADY_CHECKED_IN")
    snapshot = await booking_snapshot(request, body.doctor_id, body.slot_id)
    previous = existing["snapshot"] or {}
    snapshot["patient_name"] = previous.get("patient_name") or "Bệnh nhân"
    snapshot["patient_email"] = previous.get("patient_email")
    try:
        async with db.begin():
            await db.execute(text(
                "SELECT pg_advisory_xact_lock(hashtextextended(:slot_id, 0))"
            ), {"slot_id": str(body.slot_id)})
            confirmed_count = await db.scalar(select(func.count()).select_from(appointments).where(
                appointments.c.slot_id == body.slot_id,
                appointments.c.status == "CONFIRMED",
                appointments.c.id != appointment_id,
            ))
            if existing["appointment_type"] == "PERIODIC":
                if confirmed_count:
                    raise AppException(409, "Khung giờ đã có lịch khác", "SLOT_UNAVAILABLE")
            else:
                periodic = await db.scalar(select(func.count()).select_from(appointments).where(
                    appointments.c.slot_id == body.slot_id,
                    appointments.c.status == "CONFIRMED",
                    appointments.c.appointment_type == "PERIODIC",
                    appointments.c.id != appointment_id,
                ))
                if periodic:
                    raise AppException(409, "Khung giờ đã dành cho khám định kỳ", "SLOT_UNAVAILABLE")
            if confirmed_count >= REQUESTED_SLOT_CAPACITY:
                raise AppException(
                    409, "Khung giờ này đã đủ 3 bệnh nhân khám theo yêu cầu", "SLOT_FULL",
                )
            row = (await db.execute(update(appointments).where(*criteria).values(
                doctor_id=body.doctor_id, slot_id=body.slot_id, snapshot=snapshot,
                branch_id=UUID(snapshot["branch_id"]),
                scheduled_at=datetime.fromisoformat(snapshot["start_time"]),
            ).returning(appointments))).mappings().one()
            await enqueue(db, row, "appointment.rescheduled", request.state.request_id)
    except IntegrityError as exc:
        original = exc.orig.__cause__ or exc.orig
        constraint = getattr(original, "constraint_name", None)
        if constraint == "uniq_active_slot":
            raise AppException(409, "Khung giờ này đã đủ 3 bệnh nhân khám theo yêu cầu", "SLOT_FULL") from exc
        raise
    return public_appointment(row)
