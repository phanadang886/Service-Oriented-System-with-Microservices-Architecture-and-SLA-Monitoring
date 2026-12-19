import uuid
from datetime import datetime, timezone
import enum
from sqlalchemy import Boolean, CheckConstraint, Column, String, Date, DateTime, Enum, JSON, Index
from services.auth.app.database import Base


class RoleEnum(str, enum.Enum):
    PATIENT = "PATIENT"
    DOCTOR = "DOCTOR"
    ADMIN = "ADMIN"
    RECEPTIONIST = "RECEPTIONIST"


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    role = Column(Enum(RoleEnum), default=RoleEnum.PATIENT, nullable=False)
    branch_id = Column(String(36), nullable=True)
    # Accounts are deactivated instead of physically deleted so appointment,
    # notification and audit history remains referentially useful.
    is_active = Column(Boolean, default=True, nullable=False, server_default="true")
    date_of_birth = Column(Date)
    phone = Column(String(10))
    gender = Column(String(20))
    province = Column(String(100))
    ward = Column(String(100))
    address = Column(String(255))
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    __table_args__ = (CheckConstraint(
        "(role = 'RECEPTIONIST' AND branch_id IS NOT NULL) OR (role <> 'RECEPTIONIST' AND branch_id IS NULL)",
        name="ck_users_reception_branch",
    ),)

    @property
    def profile_complete(self) -> bool:
        return self.role not in (RoleEnum.PATIENT, RoleEnum.DOCTOR) or all((
            self.full_name.strip(), self.email, self.date_of_birth, self.phone,
            self.gender, self.province, self.ward, self.address,
        ))


class AuditLog(Base):
    """Security-relevant staff actions kept in the Auth database."""

    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    actor_id = Column(String(36), nullable=False, index=True)
    actor_role = Column(String(20), nullable=False)
    action = Column(String(80), nullable=False, index=True)
    target_type = Column(String(40), nullable=False)
    target_id = Column(String(36), nullable=True, index=True)
    details = Column(JSON, nullable=False, default=dict, server_default="{}")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    __table_args__ = (Index("ix_audit_logs_created_at", "created_at"),)
