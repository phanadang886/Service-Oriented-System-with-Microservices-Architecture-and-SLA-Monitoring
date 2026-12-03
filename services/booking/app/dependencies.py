import os
from datetime import datetime
from uuid import UUID

import httpx
from fastapi import Request
from pydantic import AwareDatetime, BaseModel, ValidationError

from services.common.errors import AppException


class SlotDetails(BaseModel):
    slot_id: UUID
    start_time: AwareDatetime
    is_available: bool
    doctor_name: str
    department_name: str
    price: int
    doctor_user_id: UUID | None = None


class PatientDetails(BaseModel):
    full_name: str
    email: str


async def upstream(request: Request, base: str, path: str, model, *, auth: bool = False):
    headers = {"X-Request-ID": request.state.request_id}
    if auth and "Authorization" in request.headers:
        headers["Authorization"] = request.headers["Authorization"]
    try:
        response = await request.app.state.http.get(base + path, headers=headers)
        if response.status_code == 404 and not auth:
            raise AppException(404, "Không tìm thấy khung giờ của bác sĩ", "SLOT_NOT_FOUND")
        if response.status_code in (401, 404) and auth:
            raise AppException(401, "Phiên đăng nhập không còn hợp lệ", "UNAUTHORIZED")
        response.raise_for_status()
        return model.model_validate_json(response.content)
    except (httpx.HTTPError, ValidationError) as exc:
        raise AppException(503, "Dịch vụ liên quan tạm thời không sẵn sàng", "DEPENDENCY_UNAVAILABLE") from exc


async def booking_snapshot(request: Request, doctor_id: UUID, slot_id: UUID) -> dict:
    slot = await upstream(
        request, os.getenv("CATALOG_INTERNAL_URL", "http://catalog-service:8002").rstrip("/"),
        f"/internal/booking/doctors/{doctor_id}/slots/{slot_id}", SlotDetails,
    )
    if slot.slot_id != slot_id:
        raise AppException(503, "Catalog trả về khung giờ không khớp", "DEPENDENCY_UNAVAILABLE")
    if slot.start_time <= datetime.now(slot.start_time.tzinfo):
        raise AppException(409, "Khung giờ đã qua", "SLOT_EXPIRED")
    if not slot.is_available:
        raise AppException(409, "Khung giờ không mở đặt lịch", "SLOT_UNAVAILABLE")
    patient = await upstream(
        request, os.getenv("AUTH_INTERNAL_URL", "http://auth-service:8001").rstrip("/"),
        "/api/auth/me", PatientDetails, auth=True,
    )
    return {
        "start_time": slot.start_time.isoformat(),
        "doctor_name": slot.doctor_name,
        "department_name": slot.department_name,
        "price": slot.price,
        "doctor_user_id": str(slot.doctor_user_id) if slot.doctor_user_id else None,
        "patient_name": patient.full_name,
        "patient_email": patient.email,
    }
