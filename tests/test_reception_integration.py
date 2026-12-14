import asyncio
import os
from datetime import datetime, time, timedelta, timezone
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from services.auth.app.security import hash_password
from scripts.demo_profile import demo_profile


@pytest.mark.asyncio
async def test_reception_end_to_end():
    gateway = os.getenv("TEST_BOOKING_GATEWAY_URL")
    urls = [os.getenv(f"TEST_{name}_DB_URL") for name in ("AUTH", "CATALOG", "BOOKING")]
    if not gateway or not all(urls):
        pytest.skip("Set isolated gateway and Auth, Catalog, Booking database URLs")
    auth, catalog, booking = (create_async_engine(url) for url in urls)
    password = "ReceptionTest123!"
    run = uuid4().hex
    admin_id = str(uuid4())
    department_id = str(uuid4())
    auth_ids = [admin_id]
    branches = []
    bookings = []
    clinic_tz = timezone(timedelta(hours=7))
    start_of_day = datetime.combine(datetime.now(clinic_tz).date(), time.min, clinic_tz)
    try:
        async with auth.begin() as db:
            await db.execute(text("INSERT INTO users (id,email,hashed_password,full_name,role,created_at,updated_at) "
                                  "VALUES (:id,:email,:password,'Reception Admin','ADMIN',now(),now())"), {
                "id": admin_id, "email": f"admin-{run}@example.com", "password": hash_password(password),
            })
        async with catalog.begin() as db:
            await db.execute(text("INSERT INTO departments (id,name) VALUES (:id,:name)"),
                             {"id": department_id, "name": f"Reception {run}"})
        async with AsyncClient(base_url=gateway, timeout=15) as client:
            async def login(email):
                result = await client.post("/api/auth/login", json={"email": email, "password": password})
                return {"Authorization": "Bearer " + result.raise_for_status().json()["access_token"]}

            admin = await login(f"admin-{run}@example.com")
            roles = []
            for suffix in ("a", "b"):
                branch = (await client.post("/api/catalog/branches", headers=admin,
                                           json={"name": f"Reception {run} {suffix}"})).raise_for_status().json()
                branches.append(branch["id"])
                email = f"reception-{suffix}-{run}@example.com"
                account = (await client.post("/api/auth/receptionists", headers=admin, json={
                    "email": email, "password": password, "full_name": "Reception Test", "branch_id": branch["id"],
                })).raise_for_status().json()
                auth_ids.append(account["id"])
                roles.append(await login(email))
            receptionist, other = roles
            email = f"patient-{run}@example.com"
            account = (await client.post("/api/auth/register", json={"email": email, "password": password,
                       "full_name": "Reception Test Patient"})).raise_for_status().json()
            auth_ids.append(account["id"])
            patient = await login(email)
            denied = await client.get("/api/booking/appointments/my", headers=patient)
            assert denied.status_code == 403 and denied.json()["code"] == "PROFILE_INCOMPLETE"
            saved = await client.put("/api/auth/me/profile", headers=patient, json=demo_profile("Reception Test Patient"))
            patient = {"Authorization": "Bearer " + saved.raise_for_status().json()["session"]["access_token"]}
            doctor = (await client.post("/api/catalog/doctors", headers=admin, json={
                "department_id": department_id, "full_name": "Reception Test Doctor", "price": 100000,
            })).raise_for_status().json()

            for index, branch in enumerate((branches[0], branches[0], branches[0], branches[1])):
                begin = start_of_day + timedelta(days=1, hours=9 + index)
                slot = (await client.post(f"/api/catalog/doctors/{doctor['id']}/slots", headers=admin, json={
                    "branch_id": branch, "start_time": begin.isoformat(),
                    "end_time": (begin + timedelta(minutes=30)).isoformat(),
                })).raise_for_status().json()
                appointment = (await client.post("/api/booking/appointments", headers=patient, json={
                    "doctor_id": doctor["id"], "slot_id": slot["id"],
                })).raise_for_status().json()
                assert appointment["branch"]["id"] == branch
                bookings.append(appointment["id"])

            # The invariant must hold even for concurrent writers that pass the API's pre-check.
            overlapping = start_of_day + timedelta(days=1, hours=9, minutes=15)
            with pytest.raises(IntegrityError) as conflict:
                async with catalog.begin() as db:
                    await db.execute(text("INSERT INTO time_slots (id,doctor_id,branch_id,start_time,end_time,is_available,created_at) "
                                          "VALUES (:id,:doctor,:branch,:start,:end,true,now())"), {
                        "id": str(uuid4()), "doctor": doctor["id"], "branch": branches[1],
                        "start": overlapping, "end": overlapping + timedelta(minutes=30),
                    })
            assert conflict.value.orig.sqlstate == "23P01"

            root = "/api/booking/reception/appointments"
            endpoint = f"{root}/{bookings[0]}/check-in"
            assert (await client.get(root, headers=patient)).status_code == 403
            assert (await client.put(endpoint, headers=receptionist)).json()["code"] == "CHECK_IN_NOT_ELIGIBLE"
            async with booking.begin() as db:
                # Advance fixture appointments into the current clinic day without relying on wall-clock minutes left.
                await db.execute(text("UPDATE appointments SET scheduled_at=:today WHERE id=ANY(CAST(:ids AS uuid[]))"),
                                 {"today": start_of_day + timedelta(hours=9), "ids": bookings})

            listed = await client.get(root, headers=receptionist)
            assert listed.headers["cache-control"] == "no-store"
            assert {item["id"] for item in listed.raise_for_status().json()["items"]} == set(bookings[:3])
            assert (await client.put(endpoint, headers=other)).status_code == 404
            replies = await asyncio.gather(*(client.put(endpoint, headers=receptionist) for _ in range(2)))
            assert replies[0].raise_for_status().json()["checked_in_at"] == replies[1].raise_for_status().json()["checked_in_at"]
            assert replies[0].json()["checked_in_at"] is not None
            assert (await client.patch(f"/api/booking/appointments/{bookings[0]}/cancel", headers=patient)).json()["code"] == "ALREADY_CHECKED_IN"
            checked = (await client.get(root, params={"status": "CHECKED_IN"}, headers=receptionist)).raise_for_status().json()
            assert [item["id"] for item in checked["items"]] == [bookings[0]]
            assert "patient_email" not in checked["items"][0]

            # Hold a row lock while queuing both real API writers in each order.
            async def wait_for_lock(db, blockers, operation, not_pid=0):
                query = text("SELECT pid FROM pg_stat_activity WHERE datname = current_database() "
                             "AND wait_event_type = 'Lock' AND pid <> :not_pid "
                             "AND CAST(:blockers AS int[]) && pg_blocking_pids(pid) AND query ILIKE :operation")
                async with asyncio.timeout(4):
                    while True:
                        await db.execute(text("SELECT pg_stat_clear_snapshot()"))
                        pid = await db.scalar(query, {"not_pid": not_pid, "blockers": blockers,
                                                      "operation": f"%{operation}%"})
                        if pid is not None:
                            return pid
                        await asyncio.sleep(0.015)

            for identifier, first_action in zip(bookings[1:3], ("check-in", "cancel")):
                requests = {
                    "check-in": lambda: client.put(f"{root}/{identifier}/check-in", headers=receptionist),
                    "cancel": lambda: client.patch(f"/api/booking/appointments/{identifier}/cancel", headers=patient),
                }
                sql = {"check-in": "FOR UPDATE", "cancel": "UPDATE appointments SET"}
                second_action = "cancel" if first_action == "check-in" else "check-in"
                tasks = []
                try:
                    async with booking.begin() as lock, booking.connect() as observer:
                        holder = await lock.scalar(text("SELECT pg_backend_pid()"))
                        await lock.execute(text("SELECT id FROM appointments WHERE id=CAST(:id AS uuid) FOR UPDATE"),
                                           {"id": identifier})
                        tasks.append(asyncio.create_task(requests[first_action]()))
                        first_pid = await wait_for_lock(observer, [holder], sql[first_action])
                        tasks.append(asyncio.create_task(requests[second_action]()))
                        await wait_for_lock(observer, [holder, first_pid], sql[second_action], not_pid=first_pid)
                    won, lost = await asyncio.gather(*tasks)
                finally:
                    for task in tasks:
                        if not task.done():
                            task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
                assert (won.status_code, lost.status_code) == (200, 409)
                checked_in = first_action == "check-in"
                assert lost.json()["code"] == ("ALREADY_CHECKED_IN" if checked_in else "CHECK_IN_NOT_ELIGIBLE")
                async with booking.connect() as db:
                    state = (await db.execute(text("SELECT status, checked_in_at FROM appointments WHERE id=CAST(:id AS uuid)"),
                                              {"id": identifier})).one()
                assert state.status == ("CONFIRMED" if checked_in else "CANCELLED")
                assert (state.checked_in_at is not None) == checked_in
    finally:
        try:
            if bookings:
                async with booking.begin() as db:
                    await db.execute(text("DELETE FROM appointments WHERE id=ANY(CAST(:ids AS uuid[]))"), {"ids": bookings})
            async with catalog.begin() as db:
                await db.execute(text("DELETE FROM departments WHERE id=:id"), {"id": department_id})
                if branches:
                    await db.execute(text("DELETE FROM branches WHERE id=ANY(CAST(:ids AS varchar[]))"), {"ids": branches})
            async with auth.begin() as db:
                await db.execute(text("DELETE FROM users WHERE id=ANY(CAST(:ids AS varchar[]))"), {"ids": auth_ids})
        finally:
            for engine in (auth, catalog, booking):
                await engine.dispose()
