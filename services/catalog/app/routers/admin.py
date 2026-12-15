from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.catalog.app.database import get_db
from services.catalog.app.doctor_accounts import ensure_current_admin
from services.catalog.app.models import Doctor, PatientRequest
from services.catalog.app.schemas import PatientRequestAssign, PatientRequestCreate, PatientRequestView
from services.common.auth import require_role
from services.common.errors import AppException
from services.common.schemas import CurrentUser, PaginationResponse

router = APIRouter(prefix="/api/catalog", tags=["Admin"])
DB = Annotated[AsyncSession, Depends(get_db)]
Patient = Annotated[CurrentUser, Depends(require_role(["PATIENT"], complete_profile=True))]
Admin = Annotated[CurrentUser, Depends(require_role(["ADMIN"]))]


def request_view(item: PatientRequest) -> PatientRequestView:
    return PatientRequestView(
        id=item.id,
        patient_id=item.patient_id,
        patient_name=item.patient_name,
        patient_profile_id=item.patient_profile_id,
        symptoms=item.symptoms,
        consultation_type=item.consultation_type,
        department_id=item.department_id,
        department_name=item.department.name if item.department else None,
        preferred_date=item.preferred_date,
        doctor_id=item.doctor_id,
        doctor_name=item.doctor.full_name if item.doctor else None,
        status=item.status,
        created_at=item.created_at,
        assigned_at=item.assigned_at,
    )


@router.post("/patient-requests", response_model=PatientRequestView, status_code=201)
async def create_patient_request(body: PatientRequestCreate, user: Patient, db: DB):
    item = PatientRequest(
        patient_id=user.id,
        patient_name=body.patient_name,
        patient_profile_id=body.patient_profile_id,
        symptoms=body.symptoms,
        consultation_type=body.consultation_type,
        department_id=body.department_id,
        preferred_date=body.preferred_date,
    )
    db.add(item)
    await db.commit()
    item = await db.scalar(select(PatientRequest).where(PatientRequest.id == item.id))
    return request_view(item)


@router.get("/patient-requests", response_model=PaginationResponse[PatientRequestView])
async def list_my_patient_requests(
    user: Patient,
    db: DB,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    filters = [PatientRequest.patient_id == user.id, PatientRequest.consultation_type == "NORMAL"]
    query = select(PatientRequest).where(*filters).order_by(PatientRequest.created_at.desc(), PatientRequest.id)
    rows = (await db.execute(query.offset((page - 1) * limit).limit(limit))).scalars().all()
    total = await db.scalar(select(func.count()).select_from(PatientRequest).where(*filters))
    return PaginationResponse(items=[request_view(item) for item in rows], total=total or 0, page=page, limit=limit)


@router.get("/admin/requests", response_model=PaginationResponse[PatientRequestView])
async def list_patient_requests(
    request: Request,
    user: Admin,
    db: DB,
    status: Literal["PENDING", "ASSIGNED"] | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    await ensure_current_admin(request, user)
    filters = [PatientRequest.consultation_type == "NORMAL"]
    if status:
        filters.append(PatientRequest.status == status)
    query = select(PatientRequest).where(*filters).order_by(PatientRequest.created_at.desc(), PatientRequest.id)
    rows = (await db.execute(query.offset((page - 1) * limit).limit(limit))).scalars().all()
    total = await db.scalar(select(func.count()).select_from(PatientRequest).where(*filters))
    return PaginationResponse(items=[request_view(item) for item in rows], total=total or 0, page=page, limit=limit)


@router.put("/admin/requests/{request_id}/assign", response_model=PatientRequestView)
async def assign_patient_request(request_id: UUID, body: PatientRequestAssign, request: Request, user: Admin, db: DB):
    await ensure_current_admin(request, user)
    item = await db.scalar(select(PatientRequest).where(PatientRequest.id == str(request_id)))
    if item is None:
        raise AppException(404, "Không tìm thấy yêu cầu người bệnh", "PATIENT_REQUEST_NOT_FOUND")
    doctor = await db.scalar(select(Doctor).where(Doctor.id == body.doctor_id, Doctor.is_active.is_(True)))
    if doctor is None:
        raise AppException(404, "Không tìm thấy bác sĩ", "DOCTOR_NOT_FOUND")
    item.doctor_id = doctor.id
    item.status = "ASSIGNED"
    item.assigned_at = datetime.now(timezone.utc)
    await db.commit()
    item = await db.scalar(select(PatientRequest).where(PatientRequest.id == item.id))
    return request_view(item)
