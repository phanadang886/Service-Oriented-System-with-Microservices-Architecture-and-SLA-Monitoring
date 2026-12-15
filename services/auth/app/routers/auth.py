import os

import httpx
from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from services.auth.app.database import get_db
from services.auth.app.models import User, RoleEnum
from services.auth.app.schemas import (
    BranchIdentity, LoginRequest, PersonalProfileSaved, PersonalProfileView, PersonalProfileWrite,
    ProfileUpdate, ReceptionistCreate, RegisterRequest, TokenResponse, UserInToken, UserResponse,
)
from services.auth.app.security import hash_password, verify_password, create_access_token
from services.common.errors import AppException
from services.common.auth import get_current_user, require_role
from services.common.schemas import CurrentUser

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.post("/receptionists", response_model=UserResponse, status_code=201)
async def provision_receptionist(
    body: ReceptionistCreate, request: Request, response: Response,
    current_user: CurrentUser = Depends(require_role(["ADMIN"])),
    db: AsyncSession = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    role = select(User.role).where(User.id == current_user.id)
    if await db.scalar(role) != RoleEnum.ADMIN:
        raise AppException(403, "Tài khoản không còn quyền quản trị", "FORBIDDEN")
    await db.rollback()
    base = os.getenv("CATALOG_INTERNAL_URL", "http://catalog-service:8002").rstrip("/")
    try:
        branch = await request.app.state.catalog_http.get(
            f"{base}/api/catalog/branches/{body.branch_id}", headers={"X-Request-ID": request.state.request_id},
        )
        if branch.status_code == 404:
            raise AppException(404, "Không tìm thấy chi nhánh", "BRANCH_NOT_FOUND")
        branch.raise_for_status()
        if BranchIdentity.model_validate_json(branch.content).id != body.branch_id:
            raise AppException(503, "Không xác minh được chi nhánh", "DEPENDENCY_UNAVAILABLE")
    except (httpx.HTTPError, ValidationError) as exc:
        raise AppException(503, "Không xác minh được chi nhánh", "DEPENDENCY_UNAVAILABLE") from exc
    if await db.scalar(role.with_for_update(read=True)) != RoleEnum.ADMIN:
        raise AppException(403, "Tài khoản không còn quyền quản trị", "FORBIDDEN")
    user = User(email=body.email, full_name=body.full_name, hashed_password=hash_password(body.password),
                role=RoleEnum.RECEPTIONIST, branch_id=str(body.branch_id))
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        if await db.scalar(select(User.id).where(User.email == body.email)):
            raise AppException(409, "Email này đã được sử dụng", "EMAIL_EXISTS") from None
        raise
    return user


@router.get("/admin/patients")
async def search_patients(
    user: CurrentUser = Depends(require_role(["ADMIN"])),
    db: AsyncSession = Depends(get_db),
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
):
    stored = await db.scalar(select(User.role).where(User.id == user.id))
    if stored != RoleEnum.ADMIN:
        raise AppException(403, "Tài khoản không còn quyền quản trị", "FORBIDDEN")
    filters = [User.role == RoleEnum.PATIENT]
    term = (q or "").strip()
    if term:
        pattern = f"%{term}%"
        filters.append(or_(
            User.full_name.ilike(pattern), User.email.ilike(pattern),
            User.phone.ilike(pattern), User.province.ilike(pattern),
            User.ward.ilike(pattern), User.address.ilike(pattern),
            User.gender.ilike(pattern), cast(User.date_of_birth, String).ilike(pattern),
        ))
    total = await db.scalar(select(func.count()).select_from(User).where(*filters))
    rows = (await db.execute(
        select(User).where(*filters).order_by(User.full_name, User.id)
        .offset((page - 1) * limit).limit(limit)
    )).scalars().all()
    return {
        "items": [{"id": row.id, "email": row.email, "full_name": row.full_name} for row in rows],
        "total": total or 0, "page": page, "limit": limit,
    }


@router.get("/admin/patients/{patient_id}")
async def patient_detail(
    patient_id: str,
    user: CurrentUser = Depends(require_role(["ADMIN"])),
    db: AsyncSession = Depends(get_db),
):
    stored = await db.scalar(select(User.role).where(User.id == user.id))
    if stored != RoleEnum.ADMIN:
        raise AppException(403, "Tài khoản không còn quyền quản trị", "FORBIDDEN")
    account = await db.get(User, patient_id)
    if account is None or account.role != RoleEnum.PATIENT:
        raise AppException(404, "Không tìm thấy bệnh nhân", "PATIENT_NOT_FOUND")
    return {
        "id": account.id, "email": account.email, "full_name": account.full_name,
        "date_of_birth": account.date_of_birth, "phone": account.phone,
        "gender": account.gender, "province": account.province,
        "ward": account.ward, "address": account.address,
        "created_at": account.created_at,
    }


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    # 1. Kiểm tra email đã tồn tại hay chưa
    stmt = select(User).where(User.email == body.email)
    result = await db.execute(stmt)
    existing_user = result.scalar_one_or_none()
    if existing_user:
        raise AppException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email này đã được sử dụng",
            code="EMAIL_EXISTS"
        )

    # 2. Hash mật khẩu và tạo bản ghi User mới
    hashed = hash_password(body.password)
    new_user = User(
        email=body.email,
        hashed_password=hashed,
        full_name=body.full_name,
        role=RoleEnum(body.role)
    )
    db.add(new_user)
    try:
        await db.commit()
    except IntegrityError:
        # Hai request cùng đăng ký một email: bước kiểm tra phía trên không
        # chặn được, nhưng unique index trong database thì có. Bắt lỗi này để
        # trả 409 thay vì 500.
        await db.rollback()
        raise AppException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email này đã được sử dụng",
            code="EMAIL_EXISTS"
        )
    await db.refresh(new_user)

    return new_user


@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    # 1. Tìm user theo email
    stmt = select(User).where(User.email == body.email)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    # 2. Kiểm tra tài khoản và mật khẩu
    # Trả về cùng thông báo lỗi 401 để tránh lộ thông tin email nào đã tồn tại trong hệ thống (Quy định SRS FR-1.4)
    if not user or not verify_password(body.password, user.hashed_password):
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không chính xác",
            code="INVALID_CREDENTIALS"
        )

    # 3. Tạo JWT access token có hạn 1 giờ
    return account_session(user)


def account_session(user: User, expires_at: int | None = None) -> TokenResponse:
    access_token, expires_in = create_access_token(
        user_id=user.id,
        role=user.role.value if hasattr(user.role, "value") else str(user.role),
        email=user.email,
        profile_complete=user.profile_complete,
        expires_at=expires_at,
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserInToken(
            id=str(user.id),
            branch_id=user.branch_id,
            profile_complete=user.profile_complete,
            role=user.role.value if hasattr(user.role, "value") else str(user.role)
        )
    )


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
async def get_me(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(User).where(User.id == current_user.id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if not user:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy người dùng",
            code="USER_NOT_FOUND"
        )

    return user


@router.patch("/me", response_model=UserResponse)
async def update_me(body: ProfileUpdate, current_user: CurrentUser = Depends(get_current_user),
                    db: AsyncSession = Depends(get_db)):
    user = await get_me(current_user, db)
    user.full_name = body.full_name
    await db.commit()
    return user


@router.get("/me/profile", response_model=PersonalProfileView)
async def read_personal_profile(response: Response, current_user: CurrentUser = Depends(get_current_user),
                                db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return await get_me(current_user, db)


@router.put("/me/profile", response_model=PersonalProfileSaved)
async def save_personal_profile(body: PersonalProfileWrite, response: Response,
                                current_user: CurrentUser = Depends(require_role(["PATIENT", "DOCTOR"])),
                                db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    user = await get_me(current_user, db)
    if user.role.value != current_user.role or current_user.expires_at is None:
        raise AppException(401, "Đăng nhập lại để tiếp tục", "UNAUTHORIZED")
    for name, value in body.model_dump().items():
        setattr(user, name, value)
    await db.commit()
    return PersonalProfileSaved(profile=PersonalProfileView.model_validate(user),
                                session=account_session(user, current_user.expires_at))
