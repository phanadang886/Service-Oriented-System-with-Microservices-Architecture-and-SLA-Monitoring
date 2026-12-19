import os
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

import httpx
from fastapi import Request
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, ValidationError
from typing import Annotated

from services.common.errors import AppException


class SlotDetails(BaseModel):
    slot_id: UUID
    start_time: AwareDatetime
    end_time: AwareDatetime | None = None
    is_available: bool
    doctor_name: str
    department_name: str
    price: int
    doctor_user_id: UUID | None = None
    branch_id: UUID
    branch_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class PatientDetails(BaseModel):
    full_name: str
    email: str


async def upstream(
    request: Request, base: str, path: str, model, *, auth: bool = False,
    params: dict[str, str] | None = None,
    not_found: tuple[str, str] = ("Không tìm thấy khung giờ của bác sĩ", "SLOT_NOT_FOUND"),
):
    headers = {"X-Request-ID": request.state.request_id}
    if auth and "Authorization" in request.headers:
        headers["Authorization"] = request.headers["Authorization"]
    try:
        response = await request.app.state.http.get(base + path, headers=headers, params=params)
        if response.status_code == 404 and not auth:
            raise AppException(404, *not_found)
        if response.status_code in (401, 404) and auth:
            raise AppException(401, "Phiên đăng nhập không còn hợp lệ", "UNAUTHORIZED")
        response.raise_for_status()
        return model.model_validate_json(response.content)
    except (httpx.HTTPError, ValidationError) as exc:
        raise AppException(503, "Dịch vụ liên quan tạm thời không sẵn sàng", "DEPENDENCY_UNAVAILABLE") from exc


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


class PeriodicSlotList(BaseModel):
    slots: list[PeriodicSlot]


class ScheduleSlot(BaseModel):
    slot_id: UUID
    start_time: AwareDatetime


class ScheduleSlots(BaseModel):
    slots: list[ScheduleSlot] = Field(max_length=100)
    has_more: bool


async def periodic_catalog_slots(
    request: Request, day: date, branch_id: UUID | None, department_id: UUID | None = None,
) -> PeriodicSlotList:
    base = os.getenv("CATALOG_INTERNAL_URL", "http://catalog-service:8002").rstrip("/")
    params = {"date": day.isoformat()}
    if branch_id is not None:
        params["branch_id"] = str(branch_id)
    if department_id is not None:
        params["department_id"] = str(department_id)
    return await upstream(
        request, base, "/internal/booking/periodic/slots", PeriodicSlotList,
        params=params, not_found=("Không có khung giờ khám định kỳ", "PERIODIC_SLOT_UNAVAILABLE"),
    )


async def doctor_schedule_slots(
    request: Request, doctor_id: UUID, user_id: UUID, start: datetime, end: datetime,
    cursor: ScheduleSlot | None,
) -> ScheduleSlots:
    params = {"user_id": str(user_id), "start": start.isoformat(), "end": end.isoformat()}
    if cursor is not None:
        params.update(after_time=cursor.start_time.isoformat(), after_id=str(cursor.slot_id))
    result = await upstream(
        request, os.getenv("CATALOG_INTERNAL_URL", "http://catalog-service:8002").rstrip("/"),
        f"/internal/booking/doctors/{doctor_id}/schedule", ScheduleSlots,
        params=params,
        not_found=("Không tìm thấy bác sĩ", "DOCTOR_NOT_FOUND"),
    )
    if result.has_more and not result.slots:
        raise AppException(503, "Catalog trả về trang khung giờ không hợp lệ", "DEPENDENCY_UNAVAILABLE")
    if cursor is not None and any((slot.start_time, slot.slot_id) <= (cursor.start_time, cursor.slot_id) for slot in result.slots):
        raise AppException(503, "Catalog trả về trang khung giờ không hợp lệ", "DEPENDENCY_UNAVAILABLE")
    return result


class PatientAccount(BaseModel):
    id: UUID
    email: str
    full_name: str
    role: str


async def patient_account(request: Request, patient_id: UUID) -> PatientAccount:
    base = os.getenv("AUTH_INTERNAL_URL", "http://auth-service:8001").rstrip("/")
    return await upstream(
        request, base, f"/internal/auth/users/{patient_id}", PatientAccount,
        not_found=("Không tìm thấy bệnh nhân", "PATIENT_NOT_FOUND"),
    )


async def booking_snapshot(request: Request, doctor_id: UUID, slot_id: UUID) -> dict:
    slot = await upstream(
        request, os.getenv("CATALOG_INTERNAL_URL", "http://catalog-service:8002").rstrip("/"),
        f"/internal/booking/doctors/{doctor_id}/slots/{slot_id}", SlotDetails,
    )
    if slot.slot_id != slot_id:
        raise AppException(503, "Catalog trả về khung giờ không khớp", "DEPENDENCY_UNAVAILABLE")
    if slot.start_time <= datetime.now(slot.start_time.tzinfo):
        raise AppException(409, "Khung giờ đã qua", "SLOT_EXPIRED")
    clinic_tz = timezone(timedelta(hours=7))
    if slot.start_time.astimezone(clinic_tz).date() > datetime.now(clinic_tz).date() + timedelta(days=14):
        raise AppException(409, "Chỉ đặt lịch trong 14 ngày tới", "SLOT_OUT_OF_RANGE")
    if not slot.is_available:
        raise AppException(409, "Khung giờ không mở đặt lịch", "SLOT_UNAVAILABLE")
    patient = await upstream(
        request, os.getenv("AUTH_INTERNAL_URL", "http://auth-service:8001").rstrip("/"),
        "/api/auth/me", PatientDetails, auth=True,
    )
    return {
        "start_time": slot.start_time.isoformat(),
        "end_time": slot.end_time.isoformat() if slot.end_time else None,
        "doctor_name": slot.doctor_name,
        "department_name": slot.department_name,
        "price": slot.price,
        "branch_id": str(slot.branch_id),
        "branch_name": slot.branch_name,
        "doctor_user_id": str(slot.doctor_user_id) if slot.doctor_user_id else None,
        "patient_name": patient.full_name,
        "patient_email": patient.email,
    }
