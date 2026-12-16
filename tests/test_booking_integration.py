"""Exercise Booking concurrency on an isolated running stack with a free slot."""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from scripts.demo_profile import demo_profile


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
async def test_slot_capacity_accepts_three_of_four_concurrent_patients():
    gateway = os.getenv("TEST_BOOKING_GATEWAY_URL")
    doctor = os.getenv("TEST_BOOKING_DOCTOR_ID")
    slot = os.getenv("TEST_BOOKING_SLOT_ID")
    if not all((gateway, doctor, slot)):
        pytest.skip("Set TEST_BOOKING_GATEWAY_URL, TEST_BOOKING_DOCTOR_ID and TEST_BOOKING_SLOT_ID with a free slot")

    async with AsyncClient(base_url=gateway, timeout=15) as client:
        headers = []
        for _ in range(4):
            credentials = {"email": f"booking-{uuid4().hex}@example.com", "password": "Booking123!"}
            register = await client.post(
                "/api/auth/register",
                json={**credentials, "full_name": "Booking test", "role": "PATIENT"},
            )
            assert register.status_code == 201, register.text
            login = await client.post("/api/auth/login", json=credentials)
            assert login.status_code == 200, login.text
            signed_in = {"Authorization": f"Bearer {login.json()['access_token']}"}
            saved = await client.put("/api/auth/me/profile", headers=signed_in, json=demo_profile("Booking test"))
            headers.append({"Authorization": "Bearer " + saved.raise_for_status().json()["session"]["access_token"]})

        responses = await asyncio.gather(*(
            client.post(
                "/api/booking/appointments", headers=auth, json={"doctor_id": doctor, "slot_id": slot},
            )
            for auth in headers
        ))
        try:
            assert sorted(res.status_code for res in responses) == [201, 201, 201, 409], [
                res.text for res in responses
            ]
            rejected = next(res for res in responses if res.status_code == 409)
            assert rejected.json()["code"] == "SLOT_FULL"
        finally:
            for res, auth in zip(responses, headers):
                if res.status_code == 201:
                    appointment = res.json()["id"]
                    await client.patch(
                        f"/api/booking/appointments/{appointment}/cancel",
                        headers=auth, json={"reason": "Booking integration test completed"},
                    )


@pytest.mark.asyncio
async def test_doctor_schedule_uses_catalog_ownership_and_local_slot_dates():
    gateway = os.getenv("TEST_BOOKING_GATEWAY_URL")
    booking_url = os.getenv("TEST_BOOKING_DB_URL")
    catalog_url = os.getenv("TEST_CATALOG_DB_URL")
    if not all((gateway, booking_url, catalog_url)):
        pytest.skip("Set TEST_BOOKING_GATEWAY_URL, TEST_BOOKING_DB_URL and TEST_CATALOG_DB_URL")

    async with AsyncClient(base_url=gateway, timeout=15) as client:
        async def register(role):
            credentials = {"email": f"schedule-{uuid4().hex}@example.com", "password": "Schedule123!"}
            reply = await client.post("/api/auth/register", json={**credentials, "full_name": "Schedule test", "role": role})
            assert reply.status_code == 201, reply.text
            login = await client.post("/api/auth/login", json=credentials)
            assert login.status_code == 200, login.text
            session = {"Authorization": f"Bearer {login.json()['access_token']}"}
            saved = await client.put("/api/auth/me/profile", headers=session, json=demo_profile("Schedule test"))
            return reply.json()["id"], {"Authorization": "Bearer " + saved.raise_for_status().json()["session"]["access_token"]}

        owner, owner_headers = await register("DOCTOR")
        _, other_headers = await register("DOCTOR")
        patient, patient_headers = await register("PATIENT")
        catalog_db = create_async_engine(catalog_url)
        booking_db = create_async_engine(booking_url)
        department, doctor = str(uuid4()), str(uuid4())
        first, second, cancelled, outside = (str(uuid4()) for _ in range(4))
        slots = {
            first: datetime(2030, 2, 1, 16, 45, tzinfo=timezone.utc),
            second: datetime(2030, 2, 1, 17, 0, tzinfo=timezone.utc),
            cancelled: datetime(2030, 2, 2, 3, 0, tzinfo=timezone.utc),
            outside: datetime(2030, 2, 2, 17, 0, tzinfo=timezone.utc),
        }
        appointments = {slot: str(uuid4()) for slot in slots}
        path = f"/api/booking/doctors/{doctor}/schedule"
        query = {"date_from": "2030-02-01", "days": 2}
        try:
            async with catalog_db.begin() as conn:
                await conn.execute(text("INSERT INTO departments (id, name) VALUES (:id, :name)"),
                                   {"id": department, "name": f"Schedule {department}"})
                await conn.execute(text("INSERT INTO doctors (id, user_id, department_id, full_name, price, is_active) "
                                        "VALUES (:id, :user, :department, 'Test doctor', 0, true)"),
                                   {"id": doctor, "user": owner, "department": department})
                for slot, start in slots.items():
                    await conn.execute(text("INSERT INTO time_slots (id, doctor_id, start_time, end_time, is_available, created_at) "
                                            "VALUES (:id, :doctor, :start, :end, true, now())"),
                                       {"id": slot, "doctor": doctor, "start": start, "end": start + timedelta(minutes=15)})
                # Place both confirmed appointments past the first internal batch.
                await conn.execute(text("INSERT INTO time_slots (id, doctor_id, start_time, end_time, is_available, created_at) "
                                        "SELECT gen_random_uuid(), :doctor, start, start + interval '1 minute', true, now() "
                                        "FROM generate_series(TIMESTAMPTZ '2030-02-01 13:00Z', "
                                        "TIMESTAMPTZ '2030-02-01 14:39Z', interval '1 minute') AS start"), {"doctor": doctor})
            async with booking_db.begin() as conn:
                for slot in slots:
                    await conn.execute(text("INSERT INTO appointments (id, patient_id, doctor_id, slot_id, status) "
                                            "VALUES (:id, :patient, :doctor, :slot, :status)"),
                                       {"id": appointments[slot], "patient": patient, "doctor": doctor, "slot": slot,
                                        "status": "CANCELLED" if slot == cancelled else "CONFIRMED"})
                await conn.execute(text("UPDATE appointments SET snapshot = CAST(:snapshot AS jsonb) WHERE id = :id"),
                                   {"snapshot": '{"patient_name":"Test Patient","patient_email":"private@example.com"}',
                                    "id": appointments[second]})

            assert (await client.get(path, params=query, headers=patient_headers)).status_code == 403
            denied = await client.get(path, params=query, headers=other_headers)
            missing = await client.get(f"/api/booking/doctors/{uuid4()}/schedule", params=query, headers=owner_headers)
            assert denied.status_code == missing.status_code == 404
            assert denied.json()["code"] == missing.json()["code"] == "DOCTOR_NOT_FOUND"

            result = await client.get(path, params=query, headers=owner_headers)
            assert result.status_code == 200, result.text
            body = result.json()
            assert body["total"] == 2
            assert [(day["date"], [row["id"] for row in day["appointments"]]) for day in body["items"]] == [
                ("2030-02-01", [appointments[first]]), ("2030-02-02", [appointments[second]]),
            ]
            assert body["items"][1]["appointments"][0]["slot"]["id"] == second
            assert body["items"][0]["appointments"][0]["patient_name"] is None
            assert body["items"][1]["appointments"][0]["patient_name"] == "Test Patient"
            assert "private@example.com" not in result.text
            page = await client.get(path, params={**query, "page": 2, "limit": 1}, headers=owner_headers)
            assert page.json()["items"] == body["items"][1:]
            assert page.json()["total"] == 2
            empty = await client.get(path, params={"date_from": "2030-02-04"}, headers=owner_headers)
            assert empty.status_code == 200
            assert empty.json() == {"items": [], "total": 0, "page": 1, "limit": 20}
            invalid = await client.get(path, params={**query, "days": 32}, headers=owner_headers)
            assert invalid.status_code == 422
            for invalid_date in ("0001-01-01", "9999-12-31"):
                result = await client.get(path, params={**query, "date_from": invalid_date}, headers=owner_headers)
                assert result.status_code == 422

            for change in ("is_active = false", "is_active = true, user_id = NULL"):
                async with catalog_db.begin() as conn:
                    await conn.execute(text(f"UPDATE doctors SET {change} WHERE id = :id"), {"id": doctor})
                result = await client.get(path, params=query, headers=owner_headers)
                assert result.status_code == 404
                assert result.json()["code"] == "DOCTOR_NOT_FOUND"
        finally:
            async with booking_db.begin() as conn:
                await conn.execute(text("DELETE FROM appointments WHERE doctor_id = :doctor"), {"doctor": doctor})
            async with catalog_db.begin() as conn:
                await conn.execute(text("DELETE FROM departments WHERE id = :id"), {"id": department})
            await booking_db.dispose()
            await catalog_db.dispose()
