from datetime import date, datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.catalog.app.database import get_db
from services.catalog.app.doctor_accounts import ensure_current_staff, record_audit
from services.catalog.app.models import Doctor, DoctorQuestion, PatientRequest
from services.catalog.app.routers.questions import QuestionView, replies_for, view as question_view
from services.catalog.app.schemas import (
    InboxResolve, PatientRequestAssign, PatientRequestCreate, PatientRequestView,
)
from services.common.auth import require_role
from services.common.errors import AppException
from services.common.schemas import CurrentUser, PaginationResponse

router = APIRouter(prefix="/api/catalog", tags=["Admin"])
DB = Annotated[AsyncSession, Depends(get_db)]
Patient = Annotated[CurrentUser, Depends(require_role(["PATIENT"], complete_profile=True))]
Staff = Annotated[CurrentUser, Depends(require_role(["ADMIN", "RECEPTIONIST"]))]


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
        resolved_at=item.resolved_at,
        resolved_by=item.resolved_by,
    )


def inbox_filters(created_at, q, date_from, date_to, resolved, name_column, resolved_column):
    filters = []
    if q and q.strip():
        filters.append(name_column.ilike(f"%{q.strip()}%"))
    local_date = func.date(func.timezone("Asia/Ho_Chi_Minh", created_at))
    if date_from:
        filters.append(local_date >= date_from)
    if date_to:
        filters.append(local_date <= date_to)
    if resolved is not None:
        filters.append(resolved_column.is_not(None) if resolved else resolved_column.is_(None))
    return filters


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
    user: Staff,
    db: DB,
    status: Literal["PENDING", "ASSIGNED"] | None = None,
    q: str | None = Query(default=None, max_length=100),
    date_from: date | None = None,
    date_to: date | None = None,
    resolved: bool | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    await ensure_current_staff(request, user)
    filters = [PatientRequest.consultation_type == "NORMAL"]
    if status:
        filters.append(PatientRequest.status == status)
    filters.extend(inbox_filters(
        PatientRequest.created_at, q, date_from, date_to, resolved,
        PatientRequest.patient_name, PatientRequest.resolved_at,
    ))
    query = select(PatientRequest).where(*filters).order_by(PatientRequest.created_at.desc(), PatientRequest.id)
    rows = (await db.execute(query.offset((page - 1) * limit).limit(limit))).scalars().all()
    total = await db.scalar(select(func.count()).select_from(PatientRequest).where(*filters))
    return PaginationResponse(items=[request_view(item) for item in rows], total=total or 0, page=page, limit=limit)


@router.put("/admin/requests/{request_id}/assign", response_model=PatientRequestView)
async def assign_patient_request(request_id: UUID, body: PatientRequestAssign, request: Request, user: Staff, db: DB):
    await ensure_current_staff(request, user)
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
    await record_audit(request, user, "ASSIGN_PATIENT_REQUEST", "PATIENT_REQUEST", item.id,
                       {"doctor_id": doctor.id})
    item = await db.scalar(select(PatientRequest).where(PatientRequest.id == item.id))
    return request_view(item)


@router.put("/admin/requests/{request_id}/resolve", response_model=PatientRequestView)
async def resolve_patient_request(
    request_id: UUID, body: InboxResolve, request: Request, user: Staff, db: DB,
):
    await ensure_current_staff(request, user)
    item = await db.scalar(select(PatientRequest).where(PatientRequest.id == str(request_id)))
    if item is None:
        raise AppException(404, "Không tìm thấy yêu cầu người bệnh", "PATIENT_REQUEST_NOT_FOUND")
    item.resolved_at = datetime.now(timezone.utc) if body.resolved else None
    item.resolved_by = user.id if body.resolved else None
    await db.commit()
    await record_audit(request, user, "RESOLVE_PATIENT_REQUEST", "PATIENT_REQUEST", item.id,
                       {"resolved": body.resolved})
    item = await db.scalar(select(PatientRequest).where(PatientRequest.id == item.id))
    return request_view(item)


@router.get("/admin/questions", response_model=PaginationResponse[QuestionView])
async def list_all_questions(
    request: Request,
    user: Staff,
    db: DB,
    q: str | None = Query(default=None, max_length=100),
    date_from: date | None = None,
    date_to: date | None = None,
    resolved: bool | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    await ensure_current_staff(request, user)
    filters = []
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        filters.append(or_(DoctorQuestion.patient_name.ilike(pattern), DoctorQuestion.question.ilike(pattern)))
    local_date = func.date(func.timezone("Asia/Ho_Chi_Minh", DoctorQuestion.created_at))
    if date_from:
        filters.append(local_date >= date_from)
    if date_to:
        filters.append(local_date <= date_to)
    if resolved is not None:
        filters.append(DoctorQuestion.resolved_at.is_not(None) if resolved else DoctorQuestion.resolved_at.is_(None))
    query = select(DoctorQuestion, Doctor.full_name).outerjoin(
        Doctor, Doctor.id == DoctorQuestion.doctor_id,
    ).where(*filters)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await db.execute(query.order_by(DoctorQuestion.created_at.desc(), DoctorQuestion.id)
                             .offset((page - 1) * limit).limit(limit))).all()
    replies = await replies_for(db, [question.id for question, _ in rows])
    return PaginationResponse(
        items=[
            question_view(question, name, include_patient=True, replies=replies.get(question.id))
            for question, name in rows
        ],
        total=total or 0, page=page, limit=limit,
    )


@router.put("/admin/questions/{question_id}/resolve", response_model=QuestionView)
async def resolve_question(
    question_id: UUID, body: InboxResolve, request: Request, user: Staff, db: DB,
):
    await ensure_current_staff(request, user)
    match = (await db.execute(
        select(DoctorQuestion, Doctor.full_name).outerjoin(
            Doctor, Doctor.id == DoctorQuestion.doctor_id,
        ).where(DoctorQuestion.id == str(question_id))
    )).one_or_none()
    if match is None:
        raise AppException(404, "Không tìm thấy câu hỏi", "QUESTION_NOT_FOUND")
    question, doctor_name = match
    question.resolved_at = datetime.now(timezone.utc) if body.resolved else None
    question.resolved_by = user.id if body.resolved else None
    await db.commit()
    await record_audit(request, user, "RESOLVE_QUESTION", "QUESTION", question.id,
                       {"resolved": body.resolved})
    return question_view(question, doctor_name, include_patient=True)
