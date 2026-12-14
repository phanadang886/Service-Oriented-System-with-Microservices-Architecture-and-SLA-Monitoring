import asyncio
import os
from uuid import uuid4

from httpx import AsyncClient
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from scripts.demo_profile import demo_profile


@pytest.mark.asyncio
async def test_private_answers_are_serialized_in_postgresql():
    gateway = os.getenv("TEST_BOOKING_GATEWAY_URL")
    database = os.getenv("TEST_CATALOG_DB_URL")
    if not gateway or not database:
        pytest.skip("Set TEST_BOOKING_GATEWAY_URL and TEST_CATALOG_DB_URL for the isolated stack")

    async with AsyncClient(base_url=gateway, timeout=15) as client:
        async def register(role):
            credentials = {"email": f"question-{uuid4().hex}@example.com", "password": "QuestionDemo123!"}
            account = await client.post("/api/auth/register", json={**credentials, "full_name": "Question Test", "role": role})
            assert account.status_code == 201, account.text
            session = await client.post("/api/auth/login", json=credentials)
            headers = {"Authorization": "Bearer " + session.raise_for_status().json()["access_token"]}
            saved = await client.put("/api/auth/me/profile", headers=headers, json=demo_profile("Question Test"))
            return account.json()["id"], {"Authorization": "Bearer " + saved.raise_for_status().json()["session"]["access_token"]}

        doctor_account, doctor = await register("DOCTOR")
        _, patient = await register("PATIENT")
        catalog = create_async_engine(database)
        department_id, doctor_id, question_id = [str(uuid4()) for _ in range(3)]
        try:
            async with catalog.begin() as db:
                await db.execute(text("INSERT INTO departments (id, name) VALUES (:id, :name)"),
                                 {"id": department_id, "name": f"Question {department_id}"})
                await db.execute(text("INSERT INTO doctors (id, user_id, department_id, full_name, price, is_active) "
                                      "VALUES (:id, :user, :department, 'Question Test', 0, true)"),
                                 {"id": doctor_id, "user": doctor_account, "department": department_id})
            path = "/api/catalog/questions"
            body = {"id": question_id, "doctor_id": doctor_id, "question": "Where is the reception desk?"}
            submissions = await asyncio.gather(*(client.post(path, headers=patient, json=body) for _ in range(2)))
            assert sorted(result.status_code for result in submissions) == [200, 201], [result.text for result in submissions]
            reply_path = f"{path}/{question_id}/answer"
            replies = await asyncio.gather(*(client.put(reply_path, headers=doctor, json={"answer": answer})
                                             for answer in ("First answer", "Second answer")))
            assert sorted(result.status_code for result in replies) == [200, 409], [result.text for result in replies]
            winner = next(result.json()["answer"] for result in replies if result.status_code == 200)
            inbox = (await client.get(path, headers=patient)).raise_for_status().json()
            assert inbox["total"] == 1
            assert inbox["items"][0]["answer"] == winner
        finally:
            async with catalog.begin() as db:
                await db.execute(text("DELETE FROM departments WHERE id = :id"), {"id": department_id})
            await catalog.dispose()
