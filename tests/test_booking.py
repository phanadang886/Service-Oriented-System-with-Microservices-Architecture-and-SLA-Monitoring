from uuid import uuid4
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from services.booking.app.main import app
from services.booking.app.dependencies import SlotDetails
from services.auth.app.security import create_access_token


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["PATIENT", "DOCTOR"])
async def test_incomplete_profile_is_blocked_before_booking_database(role):
    token, _ = create_access_token(str(uuid4()), role, "onboarding@example.com")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/booking/appointments/my", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
    assert response.json()["code"] == "PROFILE_INCOMPLETE"


@pytest.mark.parametrize("branch_fields", [{}, {"branch_id": None, "branch_name": None},
    {"branch_id": uuid4(), "branch_name": "  "}])
def test_new_booking_requires_valid_branch_data(branch_fields):
    with pytest.raises(ValidationError):
        SlotDetails.model_validate({"slot_id": uuid4(), "start_time": datetime.now(timezone.utc),
            "is_available": True, "doctor_name": "Doctor", "department_name": "Dept", "price": 1, **branch_fields})


@pytest.mark.asyncio
async def test_create_requires_authentication():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/booking/appointments",
            json={"doctor_id": str(uuid4()), "slot_id": str(uuid4())},
        )
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"
    assert response.headers["X-Request-ID"]


@pytest.mark.asyncio
async def test_cancel_requires_authentication():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.patch(f"/api/booking/appointments/{uuid4()}/cancel")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_my_appointments_requires_authentication_and_reuses_request_id():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(
            "/api/booking/appointments/my", headers={"X-Request-ID": "week2-test-id"},
        )
    assert response.status_code == 401
    assert response.headers["X-Request-ID"] == "week2-test-id"


@pytest.mark.asyncio
async def test_doctor_schedule_requires_authentication():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"/api/booking/doctors/{uuid4()}/schedule")
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_reception_requires_authentication():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/api/booking/reception/appointments")).status_code == 401
        assert (await client.put(f"/api/booking/reception/appointments/{uuid4()}/check-in")).status_code == 401
