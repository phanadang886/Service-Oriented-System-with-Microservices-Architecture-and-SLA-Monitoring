from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from services.booking.app.main import app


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
