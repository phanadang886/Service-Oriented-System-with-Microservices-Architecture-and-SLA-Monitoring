"""Internal Catalog lookups for Booking. Nginx does not expose this router."""

from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import and_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from services.catalog.app.database import get_db
from services.catalog.app.models import Branch, Department, Doctor, TimeSlot
from services.common.errors import AppException

router = APIRouter(include_in_schema=False)


class ScheduleSlot(BaseModel):
    slot_id: UUID
    start_time: AwareDatetime


class ScheduleSlots(BaseModel):
    slots: list[ScheduleSlot]
    has_more: bool


@router.get("/internal/booking/doctors/{doctor_id}/schedule", response_model=ScheduleSlots)
async def booking_schedule_slots(
    doctor_id: UUID, user_id: UUID, start: AwareDatetime, end: AwareDatetime,
    after_time: AwareDatetime | None = None, after_id: UUID | None = None,
    db: AsyncSession = Depends(get_db),
):
    try:
        start, end = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
        if after_time is not None:
            after_time = after_time.astimezone(timezone.utc)
    except OverflowError as exc:
        raise AppException(422, "Khoảng ngày vượt quá giới hạn", "VALIDATION_ERROR") from exc
    if not timedelta(0) < end - start <= timedelta(days=31) or (after_time is None) != (after_id is None):
        raise AppException(422, "Khoảng ngày hoặc vị trí phân trang không hợp lệ", "VALIDATION_ERROR")

    # The outer join distinguishes an empty calendar from a missing or unowned profile.
    slot_filters = [TimeSlot.doctor_id == Doctor.id, TimeSlot.start_time >= start, TimeSlot.start_time < end]
    if after_time is not None:
        slot_filters.append(tuple_(TimeSlot.start_time, TimeSlot.id) > (after_time, str(after_id)))
    rows = (await db.execute(
        select(TimeSlot.id, TimeSlot.start_time)
        .select_from(Doctor)
        .outerjoin(TimeSlot, and_(*slot_filters))
        .where(Doctor.id == str(doctor_id), Doctor.user_id == str(user_id), Doctor.is_active.is_(True))
        .order_by(TimeSlot.start_time, TimeSlot.id)
        .limit(101)
    )).all()
    if not rows:
        raise AppException(404, "Không tìm thấy bác sĩ", "DOCTOR_NOT_FOUND")
    return ScheduleSlots(slots=[
        ScheduleSlot(slot_id=slot_id, start_time=start_time)
        for slot_id, start_time in rows[:100] if slot_id is not None
    ], has_more=len(rows) > 100)


class PeriodicSlot(BaseModel):
    slot_id: UUID
    doctor_id: UUID
    start_time: AwareDatetime
    end_time: AwareDatetime
    doctor_name: str
    department_name: str
    price: int
    branch_id: UUID
    branch_name: str


class PeriodicSlots(BaseModel):
    slots: list[PeriodicSlot]


@router.get("/internal/booking/periodic/slots", response_model=PeriodicSlots)
async def periodic_slots(
    clinic_date: date = Query(alias="date"),
    branch_id: UUID | None = None,
    department_id: UUID | None = None,
    db: AsyncSession = Depends(get_db),
):
    start = datetime.combine(clinic_date, time.min, timezone(timedelta(hours=7)))
    end = start + timedelta(days=1)
    filters = [
        Doctor.is_active.is_(True), TimeSlot.is_available.is_(True),
        TimeSlot.start_time >= start, TimeSlot.start_time < end,
    ]
    if branch_id is not None:
        filters.append(TimeSlot.branch_id == str(branch_id))
    if department_id is not None:
        filters.append(Doctor.department_id == str(department_id))
    else:
        # Không chọn khoa: khám thông thường dùng pool bác sĩ đa khoa.
        # Khi người bệnh đã chọn khoa, cho phép hệ thống chọn bác sĩ đang
        # mở lịch trong chính khoa đó (không bắt buộc cờ đa khoa).
        filters.append(Doctor.is_general_practice.is_(True))
    rows = (await db.execute(
        select(TimeSlot, Doctor.full_name, Doctor.price, Department.name, TimeSlot.branch_id, Branch.name)
        .join(Doctor, Doctor.id == TimeSlot.doctor_id)
        .join(Department, Department.id == Doctor.department_id)
        .join(Branch, Branch.id == TimeSlot.branch_id)
        .where(*filters)
        .order_by(TimeSlot.start_time, Doctor.full_name)
    )).all()
    return PeriodicSlots(slots=[
        PeriodicSlot(
            slot_id=slot.id, doctor_id=slot.doctor_id, start_time=slot.start_time,
            end_time=slot.end_time, doctor_name=doctor_name, department_name=department_name,
            price=price, branch_id=slot.branch_id, branch_name=branch_name,
        )
        for slot, doctor_name, price, department_name, _, branch_name in rows
    ])


@router.get("/internal/booking/doctors/{doctor_id}/slots/{slot_id}")
async def booking_slot(doctor_id: UUID, slot_id: UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(TimeSlot, Doctor.full_name, Doctor.price, Doctor.user_id, Department.name)
        .join(Doctor, Doctor.id == TimeSlot.doctor_id)
        .join(Department, Department.id == Doctor.department_id)
        .where(TimeSlot.doctor_id == str(doctor_id), TimeSlot.id == str(slot_id), Doctor.is_active.is_(True))
    )
    row = result.one_or_none()
    if row is None:
        raise AppException(404, "Không tìm thấy khung giờ của bác sĩ", "SLOT_NOT_FOUND")
    slot, doctor_name, price, user_id, department_name = row
    return {
        "slot_id": slot.id, "start_time": slot.start_time, "end_time": slot.end_time, "is_available": slot.is_available,
        "branch_id": slot.branch_id, "branch_name": slot.branch.name,
        "doctor_name": doctor_name, "department_name": department_name,
        "price": price, "doctor_user_id": user_id,
    }
