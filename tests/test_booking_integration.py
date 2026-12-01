"""Exercise Booking concurrency on an isolated running stack with a free slot."""
import asyncio
import os
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.asyncio
async def test_database_allows_only_one_confirmed_booking_for_a_slot():
    db_url = os.getenv("TEST_BOOKING_DB_URL")
    if not db_url:
        pytest.skip("Set TEST_BOOKING_DB_URL to an isolated database with Booking migrations applied")

    engine = create_async_engine(db_url)
    slot_id, doctor_id = uuid4(), uuid4()

    async def book():
        async with engine.begin() as connection:
            await connection.execute(text(
                "INSERT INTO appointments (id, patient_id, doctor_id, slot_id, status) "
                "VALUES (:id, :patient_id, :doctor_id, :slot_id, 'CONFIRMED')"
            ), {"id": uuid4(), "patient_id": uuid4(), "doctor_id": doctor_id, "slot_id": slot_id})

    try:
        results = await asyncio.gather(book(), book(), return_exceptions=True)
        assert results.count(None) == 1, results
        failure = next(result for result in results if result is not None)
        assert isinstance(failure, IntegrityError)
        assert failure.orig.sqlstate == "23505"
        async with engine.begin() as connection:
            await connection.execute(
                text("UPDATE appointments SET status = 'CANCELLED' WHERE slot_id = :slot_id"),
                {"slot_id": slot_id},
            )
        await book()
    finally:
        try:
            async with engine.begin() as connection:
                await connection.execute(
                    text("DELETE FROM appointments WHERE slot_id = :slot_id"),
                    {"slot_id": slot_id},
                )
        finally:
            await engine.dispose()


@pytest.mark.asyncio
async def test_two_patients_contend_for_one_slot():
    gateway = os.getenv("TEST_BOOKING_GATEWAY_URL")
    doctor = os.getenv("TEST_BOOKING_DOCTOR_ID")
    slot = os.getenv("TEST_BOOKING_SLOT_ID")
    if not all((gateway, doctor, slot)):
        pytest.skip("Set TEST_BOOKING_GATEWAY_URL, TEST_BOOKING_DOCTOR_ID and TEST_BOOKING_SLOT_ID")

    async with AsyncClient(base_url=gateway, timeout=15) as client:
        headers = []
        for _ in range(2):
            credentials = {"email": f"booking-{uuid4().hex}@example.com", "password": "Booking123!"}
            register = await client.post(
                "/api/auth/register",
                json={**credentials, "full_name": "Booking test", "role": "PATIENT"},
            )
            assert register.status_code == 201, register.text
            login = await client.post("/api/auth/login", json=credentials)
            assert login.status_code == 200, login.text
            headers.append({"Authorization": f"Bearer {login.json()['access_token']}"})

        responses = await asyncio.gather(*(
            client.post(
                "/api/booking/appointments", headers=auth, json={"doctor_id": doctor, "slot_id": slot},
            )
            for auth in headers
        ))
        try:
            assert sorted(res.status_code for res in responses) == [201, 409], [res.text for res in responses]
            rejected = next(res for res in responses if res.status_code == 409)
            assert rejected.json()["code"] == "SLOT_TAKEN"
        finally:
            for res, auth in zip(responses, headers):
                if res.status_code == 201:
                    appointment = res.json()["id"]
                    await client.patch(
                        f"/api/booking/appointments/{appointment}/cancel",
                        headers=auth, json={"reason": "Booking integration test completed"},
                    )
