import pytest
import pytest_asyncio
from datetime import datetime, timezone, timedelta
import jwt
import bcrypt
from httpx import AsyncClient, ASGITransport, MockTransport, Response
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from sqlalchemy import select

from services.auth.app.main import app
from services.auth.app.database import Base, get_db
from services.auth.app.models import RoleEnum, User
from services.auth.app.config import settings
from services.common.auth import require_role, get_current_user
from services.common.schemas import CurrentUser
from fastapi import Depends
from services.auth.app.security import create_access_token


@pytest.mark.asyncio
async def test_edit_own_name_cannot_change_role_or_email():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        created = await client.post("/api/auth/register", json={
            "email": "edit-profile@example.com", "password": "Example123!", "full_name": "Tên cũ",
        })
        token, _ = create_access_token(created.json()["id"], "PATIENT", "edit-profile@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        assert (await client.patch("/api/auth/me", json={"full_name": "Tên mới"})).status_code == 401
        for body in ({"full_name": "Tên mới", "role": "ADMIN"}, {"full_name": "   "},
                     {"full_name": "Tên mới", "email": "other@example.com"}):
            assert (await client.patch("/api/auth/me", json=body, headers=headers)).status_code == 422
        result = await client.patch("/api/auth/me", json={"full_name": "  Tên mới  "}, headers=headers)
        assert result.status_code == 200
        assert result.json()["full_name"] == "Tên mới"
        assert (await client.get("/api/auth/me", headers=headers)).json() == result.json()

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["PATIENT", "DOCTOR"])
async def test_personal_profile_is_required_and_renews_token(role):
    email = f"onboarding-{role.lower()}@example.com"
    credentials = {"email": email, "password": "Onboarding123!"}
    form = {"full_name": "Tên thử", "date_of_birth": "1995-01-12", "phone": "+84901234567",
            "gender": "PREFER_NOT_TO_SAY", "province": "Hà Nội", "ward": "Cầu Giấy", "address": "Địa chỉ thử nghiệm"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post("/api/auth/register", json={**credentials, "full_name": "Tên thử", "role": role})).status_code == 201
        session = (await client.post("/api/auth/login", json=credentials)).raise_for_status().json()
        original = jwt.decode(session["access_token"], settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        assert original.get("profile_complete") is False
        headers = {"Authorization": "Bearer " + session["access_token"]}
        path = "/api/auth/me/profile"
        initial = (await client.get(path, headers=headers)).raise_for_status()
        assert initial.headers["Cache-Control"] == "no-store"
        assert initial.json()["date_of_birth"] is None
        assert initial.json()["email"] == email
        for invalid in ({"ward": " "}, {"date_of_birth": "2999-01-01"}, {"phone": "abc"}, {"role": "ADMIN"}):
            assert (await client.put(path, headers=headers, json={**form, **invalid})).status_code == 422
        saved = (await client.put(path, headers=headers, json=form)).raise_for_status().json()
        assert saved["profile"]["phone"] == "0901234567"
        assert saved["profile"]["profile_complete"] is True
        renewed = jwt.decode(saved["session"]["access_token"], settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        assert renewed["profile_complete"] is True
        assert renewed["exp"] == original["exp"]
        assert "phone" not in renewed and "date_of_birth" not in renewed
        me = (await client.get("/api/auth/me", headers=headers)).json()
        assert me["profile_complete"] is True and "phone" not in me


@pytest.mark.asyncio
async def test_receptionist_requires_admin_provisioning(monkeypatch):
    from uuid import uuid4

    branch = str(uuid4())
    account = {"email": "staff-reception@example.com", "password": "Reception123!", "full_name": "Reception"}
    def catalog(request):
        return Response(200, json={"id": branch}) if request.url.path.endswith("/" + branch) else Response(404)

    async with (AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
                AsyncClient(transport=MockTransport(catalog)) as catalog_client):
        monkeypatch.setattr(app.state, "catalog_http", catalog_client, raising=False)
        assert (await client.post("/api/auth/register", json={**account, "role": "RECEPTIONIST"})).status_code == 422
        url = "/api/auth/receptionists"
        assert (await client.post(url, json={**account, "branch_id": branch})).status_code == 401
        patient, _ = create_access_token(str(uuid4()), "PATIENT", "patient@example.com")
        assert (await client.post(url, headers={"Authorization": f"Bearer {patient}"},
                                  json={**account, "branch_id": branch})).status_code == 403
        admin_id = str(uuid4())
        admin, _ = create_access_token(admin_id, "ADMIN", "admin@example.com")
        denied = await client.post(url, headers={"Authorization": f"Bearer {admin}"},
                                   json={**account, "branch_id": branch})
        assert denied.status_code == 403
        async with TestingSessionLocal.begin() as db:
            db.add(User(id=admin_id, email="admin@example.com", hashed_password="unused", full_name="Admin", role=RoleEnum.PATIENT))
        denied = await client.post(url, headers={"Authorization": f"Bearer {admin}"},
                                   json={**account, "branch_id": branch})
        assert denied.status_code == 403
        async with TestingSessionLocal.begin() as db:
            stored = await db.get(User, admin_id)
            stored.role = RoleEnum.ADMIN
        missing = await client.post(url, headers={"Authorization": f"Bearer {admin}"},
                                    json={**account, "branch_id": str(uuid4())})
        assert missing.status_code == 404
        assert missing.json()["code"] == "BRANCH_NOT_FOUND"
        created = await client.post(url, headers={"Authorization": f"Bearer {admin}"}, json={**account, "branch_id": branch})
        assert created.status_code == 201, created.text
        assert created.json()["branch_id"] == branch
        login = await client.post("/api/auth/login", json={"email": account["email"], "password": account["password"]})
        assert login.json()["user"]["role"] == "RECEPTIONIST"
        info = await client.get("/api/auth/me", headers={"Authorization": "Bearer " + login.json()["access_token"]})
        assert info.json()["branch_id"] == branch

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False
)


async def override_get_db():
    async with TestingSessionLocal() as session:
        yield session


app.dependency_overrides[get_db] = override_get_db


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# -------------------------------------------------------------
# TEST AUTH: REGISTER
# -------------------------------------------------------------
@pytest.mark.asyncio
async def test_register_patient_success():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "email": "patient_test@example.com",
            "password": "Password123!",
            "full_name": "Nguyễn Văn A",
            "role": "PATIENT"
        }
        res = await client.post("/api/auth/register", json=payload)
        assert res.status_code == 201
        data = res.json()
        assert data["email"] == "patient_test@example.com"
        assert data["full_name"] == "Nguyễn Văn A"
        assert data["role"] == "PATIENT"
        assert "id" in data
        assert "created_at" in data

        # Kiểm tra mật khẩu trong DB thực sự là bcrypt, KHÔNG lưu plain text
        async with TestingSessionLocal() as session:
            stmt = select(User).where(User.email == "patient_test@example.com")
            user_in_db = (await session.execute(stmt)).scalar_one()
            assert user_in_db.hashed_password != "Password123!"
            assert bcrypt.checkpw("Password123!".encode(), user_in_db.hashed_password.encode())


@pytest.mark.asyncio
async def test_register_doctor_success():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "email": "doctor_test@example.com",
            "password": "DoctorPass123",
            "full_name": "BS Trần B",
            "role": "DOCTOR"
        }
        res = await client.post("/api/auth/register", json=payload)
        assert res.status_code == 201
        assert res.json()["role"] == "DOCTOR"


@pytest.mark.asyncio
async def test_register_admin_rejected():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "email": "admin_hacker@example.com",
            "password": "Password123!",
            "full_name": "Hacker",
            "role": "ADMIN"
        }
        res = await client.post("/api/auth/register", json=payload)
        assert res.status_code == 422
        assert res.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_register_duplicate_email_conflict():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "email": "duplicate@example.com",
            "password": "Password123!",
            "full_name": "Người dùng 1",
            "role": "PATIENT"
        }
        res1 = await client.post("/api/auth/register", json=payload)
        assert res1.status_code == 201

        # Đăng ký lần 2 cùng email phải trả về 409 EMAIL_EXISTS
        res2 = await client.post("/api/auth/register", json=payload)
        assert res2.status_code == 409
        assert res2.json()["code"] == "EMAIL_EXISTS"


@pytest.mark.asyncio
async def test_register_invalid_inputs():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Email sai định dạng
        res1 = await client.post("/api/auth/register", json={
            "email": "not-an-email",
            "password": "password123",
            "full_name": "Tên",
            "role": "PATIENT"
        })
        assert res1.status_code == 422

        # Password quá ngắn (< 6 ký tự)
        res2 = await client.post("/api/auth/register", json={
            "email": "valid@example.com",
            "password": "123",
            "full_name": "Tên",
            "role": "PATIENT"
        })
        assert res2.status_code == 422


# -------------------------------------------------------------
# TEST AUTH: LOGIN & JWT
# -------------------------------------------------------------
@pytest.mark.asyncio
async def test_login_success_and_jwt_format():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/auth/register", json={
            "email": "login_user@example.com",
            "password": "CorrectPassword123",
            "full_name": "Khách hàng",
            "role": "PATIENT"
        })

        res = await client.post("/api/auth/login", json={
            "email": "login_user@example.com",
            "password": "CorrectPassword123"
        })
        assert res.status_code == 200
        data = res.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] == 3600
        assert data["user"]["role"] == "PATIENT"

        # Giải mã và kiểm tra cấu trúc JWT
        token = data["access_token"]
        decoded = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        assert decoded["email"] == "login_user@example.com"
        assert decoded["role"] == "PATIENT"
        assert "exp" in decoded


@pytest.mark.asyncio
async def test_login_failed_same_error_message():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/auth/register", json={
            "email": "exist@example.com",
            "password": "CorrectPassword123",
            "full_name": "Khách hàng",
            "role": "PATIENT"
        })

        # Sai mật khẩu
        res_wrong_pw = await client.post("/api/auth/login", json={
            "email": "exist@example.com",
            "password": "WrongPassword!"
        })
        assert res_wrong_pw.status_code == 401
        assert res_wrong_pw.json()["code"] == "INVALID_CREDENTIALS"

        # Sai email (không tồn tại)
        res_wrong_email = await client.post("/api/auth/login", json={
            "email": "nonexistent@example.com",
            "password": "AnyPassword"
        })
        assert res_wrong_email.status_code == 401
        assert res_wrong_email.json()["code"] == "INVALID_CREDENTIALS"

        # Đảm bảo thông báo lỗi HOÀN TOÀN GIỐNG NHAU để chống lộ thông tin tài khoản
        assert res_wrong_pw.json()["detail"] == res_wrong_email.json()["detail"]


# -------------------------------------------------------------
# TEST AUTH: GET /ME & TOKEN VALIDATION
# -------------------------------------------------------------
@pytest.mark.asyncio
async def test_token_missing_and_invalid():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Không truyền token
        res_missing = await client.get("/api/auth/me")
        assert res_missing.status_code == 401
        assert res_missing.json()["code"] == "UNAUTHORIZED"

        # Token sai định dạng / rác
        res_bad = await client.get("/api/auth/me", headers={"Authorization": "Bearer junk-token-12345"})
        assert res_bad.status_code == 401
        assert res_bad.json()["code"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_token_expired():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Tạo token đã hết hạn 10 phút trước
        expired_payload = {
            "sub": "user-uuid-123",
            "id": "user-uuid-123",
            "email": "expired@example.com",
            "role": "PATIENT",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=10)
        }
        expired_token = jwt.encode(expired_payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

        res = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
        assert res.status_code == 401
        assert res.json()["code"] == "TOKEN_EXPIRED"


@pytest.mark.asyncio
async def test_get_me_success():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        reg_res = await client.post("/api/auth/register", json={
            "email": "me_test@example.com",
            "password": "MyPassword123",
            "full_name": "Lê Văn C",
            "role": "PATIENT"
        })
        user_id = reg_res.json()["id"]

        login_res = await client.post("/api/auth/login", json={
            "email": "me_test@example.com",
            "password": "MyPassword123"
        })
        token = login_res.json()["access_token"]

        me_res = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me_res.status_code == 200
        data = me_res.json()
        assert data["id"] == user_id
        assert data["email"] == "me_test@example.com"
        assert data["full_name"] == "Lê Văn C"
        assert data["role"] == "PATIENT"
