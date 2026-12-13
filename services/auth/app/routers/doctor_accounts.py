from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.auth.app.database import get_db
from services.auth.app.models import RoleEnum, User

router = APIRouter(include_in_schema=False)


class DoctorAccounts(BaseModel):
    ids: list[UUID] = Field(max_length=100)


@router.post('/internal/catalog/doctor-accounts', response_model=DoctorAccounts)
async def doctor_accounts(body: DoctorAccounts, db: AsyncSession = Depends(get_db)):
    ids = await db.scalars(select(User.id).where(User.id.in_([str(value) for value in body.ids]), User.role == RoleEnum.DOCTOR))
    return DoctorAccounts(ids=list(ids))
