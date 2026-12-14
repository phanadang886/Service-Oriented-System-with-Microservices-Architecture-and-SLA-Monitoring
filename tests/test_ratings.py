import asyncio
from datetime import datetime, timedelta, timezone
import os
from uuid import uuid4

from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import delete, insert, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from services.auth.app.security import create_access_token
from services.booking.app.database import get_db
from services.booking.app.main import app
from services.booking.app.models import appointments


def bearer(user_id, role="PATIENT"):
    token, _ = create_access_token(str(user_id), role, "rating-demo@example.com", profile_complete=True)
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_rating_requires_own_past_confirmed_visit_and_is_anonymous():
    database = os.getenv("TEST_BOOKING_DB_URL")
    if not database:
        pytest.skip("Set TEST_BOOKING_DB_URL to an isolated migrated PostgreSQL database")
    engine = create_async_engine(database)
    sessions = async_sessionmaker(engine)
    patient, stranger, doctor = uuid4(), uuid4(), uuid4()
    eligible, future, cancelled, no_date, racing = [uuid4() for _ in range(5)]
    now = datetime.now(timezone.utc)

    async def db_override():
        async with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = db_override
    try:
        async with engine.begin() as db:
            for identifier, when, status in (
                (eligible, now - timedelta(days=1), "CONFIRMED"),
                (future, now + timedelta(days=1), "CONFIRMED"),
                (cancelled, now - timedelta(days=1), "CANCELLED"),
                (no_date, None, "CONFIRMED"),
                (racing, now - timedelta(days=1), "CONFIRMED"),
            ):
                await db.execute(insert(appointments).values(
                    id=identifier, patient_id=patient, doctor_id=doctor, slot_id=uuid4(), status=status,
                    snapshot={"start_time": when.isoformat()} if when else None,
                ))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            me = bearer(patient)
            write = f"/api/booking/appointments/{eligible}/rating"
            public = f"/api/booking/doctors/{doctor}/ratings"
            assert (await client.put(write, json={"score": 5})).status_code == 401
            assert (await client.put(write, headers=bearer(stranger), json={"score": 5})).status_code == 404
            assert (await client.put(write, headers=bearer(patient, "DOCTOR"), json={"score": 5})).status_code == 403
            for invalid in (True, 0, 6):
                assert (await client.put(write, headers=me, json={"score": invalid})).status_code == 422
            for identifier in (future, cancelled, no_date):
                response = await client.put(f"/api/booking/appointments/{identifier}/rating", headers=me, json={"score": 5})
                assert response.status_code == 409
                assert response.json()["code"] == "RATING_NOT_ELIGIBLE"
            assert (await client.get(public)).json() == {"average": None, "count": 0}
            results = await asyncio.gather(*(client.put(write, headers=me, json={"score": value}) for value in (5, 4)))
            assert sorted(result.status_code for result in results) == [200, 409]
            score = next(result.json()["score"] for result in results if result.status_code == 200)
            assert (await client.put(write, headers=me, json={"score": score})).status_code == 200
            assert (await client.get(write, headers=me)).json() == {"score": score}
            assert (await client.get(public)).json() == {"average": score, "count": 1}
            async with engine.begin() as db:
                await db.execute(update(appointments).where(appointments.c.id == eligible).values(status="CANCELLED"))

            async def cancel_other_visit():
                async with engine.begin() as db:
                    await db.execute(update(appointments).where(appointments.c.id == racing).values(status="CANCELLED"))

            rating, _ = await asyncio.gather(
                client.put(f"/api/booking/appointments/{racing}/rating", headers=me, json={"score": 5}),
                cancel_other_visit(),
            )
            assert rating.status_code in (200, 409)
            assert (await client.get(public)).json() == {"average": None, "count": 0}
    finally:
        app.dependency_overrides.pop(get_db, None)
        async with engine.begin() as db:
            await db.execute(delete(appointments).where(appointments.c.doctor_id == doctor))
        await engine.dispose()
