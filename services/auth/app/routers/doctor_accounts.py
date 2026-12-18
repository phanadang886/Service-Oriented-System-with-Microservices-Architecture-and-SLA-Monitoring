from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.auth.app.database import get_db
from services.auth.app.models import RoleEnum, User
from services.common.errors import AppException

router = APIRouter(include_in_schema=False)


class DoctorAccounts(BaseModel):
    ids: list[UUID] = Field(max_length=100)


@router.post('/internal/catalog/doctor-accounts', response_model=DoctorAccounts)
async def doctor_accounts(body: DoctorAccounts, db: AsyncSession = Depends(get_db)):
    ids = await db.scalars(select(User.id).where(User.id.in_([str(value) for value in body.ids]), User.role == RoleEnum.DOCTOR, User.is_active.is_(True)))
    return DoctorAccounts(ids=list(ids))

@router.get('/internal/auth/users/{user_id}')
async def internal_user(user_id: str, db: AsyncSession = Depends(get_db)):
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppException(404, "Không tìm thấy tài khoản", "USER_NOT_FOUND")
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role.value}
