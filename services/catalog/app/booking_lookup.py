"""Point lookup for Booking. This router is not exposed by Nginx."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.catalog.app.database import get_db
from services.catalog.app.models import Department, Doctor, TimeSlot
from services.common.errors import AppException

router = APIRouter(include_in_schema=False)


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
        "slot_id": slot.id, "start_time": slot.start_time, "is_available": slot.is_available,
        "doctor_name": doctor_name, "department_name": department_name,
        "price": price, "doctor_user_id": user_id,
    }
