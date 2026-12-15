import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Boolean, Date, DateTime, ForeignKey, Index, Text, func, text
from sqlalchemy.orm import relationship
from services.catalog.app.database import Base

DEFAULT_BRANCH_ID = "00000000-0000-4000-8000-000000000001"


class Branch(Base):
    __tablename__ = "branches"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(120), nullable=False, unique=True)
    address = Column(String(255))


class Department(Base):
    __tablename__ = "departments"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(String(500), nullable=True)

    doctors = relationship("Doctor", back_populates="department", cascade="all, delete-orphan")


class Doctor(Base):
    __tablename__ = "doctors"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), nullable=True, index=True)
    department_id = Column(String(36), ForeignKey("departments.id", ondelete="CASCADE"), nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    title = Column(String(100), default="Bác sĩ Chuyên khoa")
    price = Column(Integer, default=250000, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_general_practice = Column(Boolean, default=False, server_default="false", nullable=False, index=True)

    department = relationship("Department", back_populates="doctors", lazy="joined")
    slots = relationship("TimeSlot", back_populates="doctor", cascade="all, delete-orphan")


class TimeSlot(Base):
    __tablename__ = "time_slots"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    doctor_id = Column(String(36), ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id = Column(String(36), ForeignKey("branches.id"), nullable=False,
                       server_default=text(f"'{DEFAULT_BRANCH_ID}'"))
    start_time = Column(DateTime(timezone=True), nullable=False)
    end_time = Column(DateTime(timezone=True), nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    doctor = relationship("Doctor", back_populates="slots")
    branch = relationship("Branch", lazy="joined")

    __table_args__ = (
        Index("idx_doctor_slot_time", "doctor_id", "start_time", "end_time"),
        Index("ix_time_slots_branch_id", "branch_id"),
    )


class DoctorQuestion(Base):
    __tablename__ = "doctor_questions"

    id = Column(String(36), primary_key=True)
    doctor_id = Column(String(36), ForeignKey("doctors.id", ondelete="CASCADE"), nullable=True)
    doctor_user_id = Column(String(36), nullable=True, index=True)
    patient_id = Column(String(36), nullable=False, index=True)
    patient_name = Column(String(255), nullable=True)
    question = Column(Text, nullable=False)
    answer = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    answered_at = Column(DateTime(timezone=True))
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by = Column(String(36), nullable=True)


class DoctorQuestionReply(Base):
    __tablename__ = "question_replies"

    id = Column(String(36), primary_key=True)
    question_id = Column(String(36), ForeignKey("doctor_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = Column(String(36), nullable=True)
    author_role = Column(String(20), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PatientRequest(Base):
    """A normal consultation request waiting for admin triage."""

    __tablename__ = "patient_requests"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    patient_id = Column(String(36), nullable=False, index=True)
    patient_profile_id = Column(String(100), nullable=True)
    patient_name = Column(String(255), nullable=False)
    symptoms = Column(Text, nullable=False)
    consultation_type = Column(String(16), nullable=False, server_default="NORMAL")
    department_id = Column(String(36), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    preferred_date = Column(Date, nullable=True)
    doctor_id = Column(String(36), ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(16), nullable=False, server_default="PENDING", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    assigned_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by = Column(String(36), nullable=True)

    department = relationship("Department", lazy="joined")
    doctor = relationship("Doctor", lazy="joined")
