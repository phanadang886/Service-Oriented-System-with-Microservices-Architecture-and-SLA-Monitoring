import re
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from services.auth.app.models import RoleEnum


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, description="Mật khẩu tối thiểu 6 ký tự")
    full_name: str = Field(min_length=2, description="Họ và tên")
    role: str = Field(default="PATIENT", description="PATIENT hoặc DOCTOR")

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        role_upper = v.upper()
        if role_upper == "ADMIN":
            raise ValueError("Người dùng không được tự đặt quyền ADMIN khi đăng ký")
        if role_upper not in [RoleEnum.PATIENT.value, RoleEnum.DOCTOR.value]:
            raise ValueError("Vai trò chỉ được là PATIENT hoặc DOCTOR")
        return role_upper


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    created_at: datetime
    branch_id: UUID | None = None
    profile_complete: bool

    class Config:
        from_attributes = True


class UserInToken(BaseModel):
    id: str
    role: str
    branch_id: UUID | None = None
    profile_complete: bool


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    full_name: str = Field(min_length=2, max_length=255)


class ReceptionistCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=2, max_length=255)
    branch_id: UUID

    @field_validator("full_name", mode="before")
    @classmethod
    def strip_name(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Mật khẩu tối đa 72 byte")
        return value


class AdminPatientCreate(BaseModel):
    """Minimum data needed for a patient account created by hospital staff."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: EmailStr
    password: str = Field(min_length=6, max_length=72)
    full_name: str = Field(min_length=2, max_length=255)

    @field_validator("full_name")
    @classmethod
    def strip_patient_name(cls, value: str) -> str:
        return value.strip()

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Mật khẩu tối đa 72 byte")
        return value


class AuditLogView(BaseModel):
    id: str
    actor_id: str
    actor_role: str
    action: str
    target_type: str
    target_id: str | None
    details: dict
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InternalAuditWrite(BaseModel):
    actor_id: str
    actor_role: str
    action: str = Field(min_length=2, max_length=80)
    target_type: str = Field(min_length=2, max_length=40)
    target_id: str | None = Field(default=None, max_length=36)
    details: dict = Field(default_factory=dict)


class BranchIdentity(BaseModel):
    id: UUID


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600
    user: UserInToken


Gender = Literal["MALE", "FEMALE", "OTHER", "PREFER_NOT_TO_SAY"]


class PersonalProfileWrite(ProfileUpdate):
    date_of_birth: date
    phone: str = Field(max_length=24)
    gender: Gender
    province: str = Field(min_length=2, max_length=100)
    ward: str = Field(min_length=2, max_length=100)
    address: str = Field(min_length=3, max_length=255)

    @field_validator("date_of_birth")
    @classmethod
    def valid_birth_date(cls, value: date) -> date:
        if not date(1900, 1, 1) <= value <= datetime.now(timezone(timedelta(hours=7))).date():
            raise ValueError("Ngày sinh phải từ năm 1900 đến hôm nay")
        return value

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        value = re.sub(r"[ .-]", "", value)
        if value.startswith("+84"):
            value = "0" + value[3:]
        if not re.fullmatch(r"0[3-9][0-9]{8}", value):
            raise ValueError("Nhập số điện thoại Việt Nam hợp lệ")
        return value

    @field_validator("full_name", "province", "ward", "address")
    @classmethod
    def plain_text(cls, value: str) -> str:
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("Không dùng ký tự điều khiển")
        return value


class PersonalProfileView(UserResponse):
    date_of_birth: date | None
    phone: str | None
    gender: Gender | None
    province: str | None
    ward: str | None
    address: str | None


class PersonalProfileSaved(BaseModel):
    profile: PersonalProfileView
    session: TokenResponse
