import os
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import uuid4

import httpx
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from services.catalog.app.database import get_db
from services.catalog.app.doctor_accounts import ensure_current_staff, record_audit, valid_doctor_accounts
from services.catalog.app.models import Doctor, DoctorQuestion, DoctorQuestionReply
from services.common.auth import require_role
from services.common.errors import AppException
from services.common.schemas import CurrentUser, PaginationResponse

router = APIRouter(prefix="/api/catalog/questions", tags=["Doctor questions"])
DB = Annotated[AsyncSession, Depends(get_db)]
Patient = Annotated[CurrentUser, Depends(require_role(["PATIENT"], complete_profile=True))]
StaffUser = Annotated[CurrentUser, Depends(require_role(["DOCTOR", "ADMIN", "RECEPTIONIST"], complete_profile=True))]
Participant = Annotated[CurrentUser, Depends(require_role(["PATIENT", "DOCTOR", "ADMIN", "RECEPTIONIST"], complete_profile=True))]


class QuestionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    id: UUID
    doctor_id: UUID | None = None
    question: str = Field(min_length=5, max_length=1000)


class AnswerWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    answer: str = Field(min_length=2, max_length=1000)


class ReplyWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    body: str = Field(min_length=2, max_length=1000)


class ReplyView(BaseModel):
    id: str
    author_role: str
    body: str
    created_at: datetime


class QuestionView(BaseModel):
    id: str
    patient_id: str | None = None
    patient_name: str | None = None
    doctor_id: str | None
    doctor_name: str
    question: str
    answer: str | None
    status: Literal["PENDING", "ANSWERED"]
    created_at: datetime
    answered_at: datetime | None
    resolved_at: datetime | None = None
    resolved_by: str | None = None
    replies: list[ReplyView] = []


def view(
    question: DoctorQuestion, doctor_name: str, *, include_patient: bool = False,
    replies: list[ReplyView] | None = None,
) -> QuestionView:
    return QuestionView(
        id=question.id,
        patient_id=question.patient_id if include_patient else None,
        patient_name=(question.patient_name or "Bệnh nhân") if include_patient else None,
        doctor_id=question.doctor_id, doctor_name=doctor_name or "Bệnh viện MedBooking",
        question=question.question, answer=question.answer,
        status="ANSWERED" if question.answer else "PENDING",
        created_at=question.created_at, answered_at=question.answered_at,
        resolved_at=question.resolved_at, resolved_by=question.resolved_by,
        replies=replies or [],
    )


async def replies_for(db, question_ids: list[str]) -> dict[str, list[ReplyView]]:
    if not question_ids:
        return {}
    rows = (await db.scalars(select(DoctorQuestionReply).where(
        DoctorQuestionReply.question_id.in_(question_ids),
    ).order_by(DoctorQuestionReply.created_at, DoctorQuestionReply.id))).all()
    grouped: dict[str, list[ReplyView]] = {}
    for row in rows:
        grouped.setdefault(row.question_id, []).append(ReplyView(
            id=row.id, author_role=row.author_role, body=row.body, created_at=row.created_at,
        ))
    return grouped


async def patient_display_name(request: Request, patient_id: str) -> str | None:
    base = os.getenv("AUTH_INTERNAL_URL", "http://auth-service:8001").rstrip("/")
    try:
        response = await request.app.state.auth_http.get(
            f"{base}/internal/auth/users/{patient_id}",
            headers={"X-Request-ID": request.state.request_id},
        )
        if response.status_code != 200:
            return None
        return response.json().get("full_name")
    except (httpx.HTTPError, ValueError):
        return None


def doctor_inbox(user_id: str):
    return (DoctorQuestion.doctor_user_id == user_id, Doctor.user_id == user_id, Doctor.is_active.is_(True))


def thread_query():
    return select(DoctorQuestion, Doctor.full_name).outerjoin(Doctor, Doctor.id == DoctorQuestion.doctor_id)


@router.get("", response_model=PaginationResponse[QuestionView], response_model_exclude_none=True)
async def list_questions(request: Request, user: Participant, db: DB, page: int = Query(1, ge=1, le=1000000),
                         limit: int = Query(20, ge=1, le=100)):
    if user.role in ("ADMIN", "RECEPTIONIST"):
        await ensure_current_staff(request, user)
    if user.role == "PATIENT":
        filters = (DoctorQuestion.patient_id == user.id,)
    elif user.role == "DOCTOR":
        filters = doctor_inbox(user.id)
    else:
        filters = ()
    query = thread_query().where(*filters)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await db.execute(query.order_by(DoctorQuestion.created_at.desc(), DoctorQuestion.id)
                             .offset((page - 1) * limit).limit(limit))).all()
    replies = await replies_for(db, [question.id for question, _ in rows])
    return {
        "items": [
            view(question, name, include_patient=user.role in ("ADMIN", "RECEPTIONIST"), replies=replies.get(question.id))
            for question, name in rows
        ],
        "total": total, "page": page, "limit": limit,
    }


@router.post("", response_model=QuestionView, status_code=201, response_model_exclude_none=True)
async def create_question(body: QuestionCreate, user: Patient, db: DB, request: Request, response: Response):
    def replay(existing, doctor_name):
        requested_doctor_id = str(body.doctor_id) if body.doctor_id else None
        if existing.patient_id != user.id or existing.doctor_id != requested_doctor_id or existing.question != body.question:
            raise AppException(409, "Mã gửi đã được sử dụng", "QUESTION_ID_REUSED")
        response.status_code = 200
        return view(existing, doctor_name)

    existing = (await db.execute(thread_query().where(DoctorQuestion.id == str(body.id)))).one_or_none()
    if existing:
        return replay(*existing)
    doctor_id = doctor_user_id = doctor_name = None
    if body.doctor_id:
        doctor = await db.scalar(select(Doctor).where(Doctor.id == str(body.doctor_id), Doctor.is_active.is_(True)))
        if doctor is None:
            raise AppException(404, "Không tìm thấy bác sĩ", "DOCTOR_NOT_FOUND")
        if not doctor.user_id:
            raise AppException(409, "Bác sĩ chưa mở hộp thư hỏi đáp", "QUESTIONS_UNAVAILABLE")
        doctor_id, doctor_user_id = doctor.id, doctor.user_id
        await db.rollback()
        if doctor_user_id not in await valid_doctor_accounts(request, [doctor_user_id]):
            raise AppException(409, "Bác sĩ chưa mở hộp thư hỏi đáp", "QUESTIONS_UNAVAILABLE")
        # Recheck the assignment after calling Auth, then keep it stable until insertion.
        doctor_name = await db.scalar(select(Doctor.full_name).where(
            Doctor.id == doctor_id, Doctor.user_id == doctor_user_id, Doctor.is_active.is_(True),
        ).with_for_update(read=True))
        if doctor_name is None:
            raise AppException(409, "Bác sĩ chưa mở hộp thư hỏi đáp", "QUESTIONS_UNAVAILABLE")
    question = DoctorQuestion(id=str(body.id), doctor_id=doctor_id, doctor_user_id=doctor_user_id,
                              patient_id=user.id, patient_name=await patient_display_name(request, user.id),
                              question=body.question)
    db.add(question)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = (await db.execute(thread_query().where(DoctorQuestion.id == str(body.id)))).one_or_none()
        if existing:
            return replay(*existing)
        raise
    return view(question, doctor_name or "Bệnh viện MedBooking")


@router.put("/{question_id}/answer", response_model=QuestionView, response_model_exclude_none=True)
async def answer_question(question_id: UUID, body: AnswerWrite, request: Request, user: StaffUser, db: DB):
    if user.role in ("ADMIN", "RECEPTIONIST"):
        await ensure_current_staff(request, user)
    owned = thread_query().where(DoctorQuestion.id == str(question_id))
    if user.role == "DOCTOR":
        owned = owned.where(*doctor_inbox(user.id))
    match = (await db.execute(owned)).one_or_none()
    if match is None:
        raise AppException(404, "Không tìm thấy câu hỏi", "QUESTION_NOT_FOUND")
    question, doctor_name = match
    if question.answer is None:
        if user.role == "DOCTOR":
            current_profile = select(Doctor.id).where(
                Doctor.id == question.doctor_id, Doctor.user_id == user.id, Doctor.is_active.is_(True),
            ).exists()
            answer_filter = (DoctorQuestion.doctor_user_id == user.id, current_profile)
        else:
            answer_filter = ()
        await db.execute(update(DoctorQuestion).where(
            DoctorQuestion.id == question.id, DoctorQuestion.answer.is_(None), *answer_filter,
        ).values(answer=body.answer, answered_at=datetime.now(timezone.utc)))
        match = (await db.execute(owned.execution_options(populate_existing=True))).one_or_none()
        if match is None:
            raise AppException(404, "Không tìm thấy câu hỏi", "QUESTION_NOT_FOUND")
        question, doctor_name = match
    if question.answer != body.answer:
        raise AppException(409, "Câu hỏi đã được trả lời", "QUESTION_ALREADY_ANSWERED")
    await db.commit()
    if user.role in ("ADMIN", "RECEPTIONIST"):
        await record_audit(request, user, "ANSWER_QUESTION", "QUESTION", question.id, {})
    replies = await replies_for(db, [question.id])
    return view(question, doctor_name, include_patient=user.role in ("ADMIN", "RECEPTIONIST"), replies=replies.get(question.id))


@router.post("/{question_id}/replies", response_model=QuestionView, response_model_exclude_none=True)
async def add_reply(question_id: UUID, body: ReplyWrite, request: Request, user: StaffUser, db: DB):
    if user.role in ("ADMIN", "RECEPTIONIST"):
        await ensure_current_staff(request, user)
    owned = thread_query().where(DoctorQuestion.id == str(question_id))
    if user.role == "DOCTOR":
        owned = owned.where(*doctor_inbox(user.id))
    match = (await db.execute(owned)).one_or_none()
    if match is None:
        raise AppException(404, "Không tìm thấy câu hỏi", "QUESTION_NOT_FOUND")
    question, doctor_name = match
    if user.role == "DOCTOR":
        profile = select(Doctor.id).where(
            Doctor.id == question.doctor_id, Doctor.user_id == user.id, Doctor.is_active.is_(True),
        ).exists()
        if not await db.scalar(profile):
            raise AppException(404, "Không tìm thấy câu hỏi", "QUESTION_NOT_FOUND")
    now = datetime.now(timezone.utc)
    db.add(DoctorQuestionReply(
        id=str(uuid4()), question_id=question.id, author_id=user.id,
        author_role=user.role, body=body.body, created_at=now,
    ))
    question.answer = body.body
    question.answered_at = now
    await db.commit()
    if user.role in ("ADMIN", "RECEPTIONIST"):
        await record_audit(request, user, "REPLY_QUESTION", "QUESTION", question.id, {})
    replies = await replies_for(db, [question.id])
    return view(question, doctor_name, include_patient=user.role in ("ADMIN", "RECEPTIONIST"), replies=replies.get(question.id))
