"""Integration checks against a test PostgreSQL database and Redis instance."""
import asyncio
import json
import os
from contextlib import suppress
from datetime import datetime, timezone
from uuid import uuid4

import pytest
import pytest_asyncio
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from services.notification.app import worker
from services.notification.app.models import Base, DeadLetterEvent, Notification


def test_queue_length_includes_unread_lag_and_clamps_negative():
    assert worker.queue_length(pending=0, lag=0) == 0
    assert worker.queue_length(pending=3, lag=5) == 8
    assert worker.queue_length(pending=2, lag=None) == 2
    assert worker.queue_length(pending=1, lag=-7) == 1
    assert worker.record_queue_length(3, 5) == 8
    assert worker.REDIS_QUEUE._value.get() == 8


@pytest_asyncio.fixture
async def notification_store():
    db_url = os.getenv("TEST_NOTIFICATION_DB_URL")
    redis_url = os.getenv("TEST_NOTIFICATION_REDIS_URL")
    if not db_url or not redis_url:
        pytest.skip("Set TEST_NOTIFICATION_DB_URL and TEST_NOTIFICATION_REDIS_URL")

    name = f"test_notification_{uuid4().hex}"
    engine = create_async_engine(db_url, execution_options={"schema_translate_map": {None: name}})
    redis = Redis.from_url(redis_url, decode_responses=True)
    async with engine.begin() as conn:
        await conn.execute(CreateSchema(name))
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield redis, async_sessionmaker(engine), name
    finally:
        await redis.delete(name)
        await redis.aclose()
        async with engine.begin() as conn:
            await conn.execute(DropSchema(name, cascade=True))
        await engine.dispose()


def make_event(event_type="appointment.created"):
    return {
        "event_id": str(uuid4()),
        "event_type": event_type,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "payload": {
            "patient_id": str(uuid4()),
            "doctor_id": str(uuid4()),
            "doctor_name": "BS. Nguyễn Văn A",
            "department_name": "Nội",
            "start_time": "2027-01-10T02:00:00Z",
        },
    }


async def wait_for_drain(redis, stream, expect_delivered_through):
    async def drained():
        while True:
            groups = await redis.xinfo_groups(stream)
            if groups and groups[0]["last-delivered-id"] == expect_delivered_through and not groups[0]["pending"]:
                return
            await asyncio.sleep(0.05)
    await asyncio.wait_for(drained(), timeout=10)


@pytest.mark.asyncio
async def test_duplicate_bad_event_and_redelivery_after_restart(notification_store, monkeypatch, caplog):
    redis, sessions, stream = notification_store
    monkeypatch.setattr(worker, "RETRY_IDLE_MS", 0)
    caplog.set_level("INFO", logger=worker.logger.name)
    created = make_event()
    cancelled = {**created, "event_id": str(uuid4()), "event_type": "appointment.cancelled"}

    await worker.ensure_group(redis, stream)
    # Redis delivered this entry to a consumer that stopped before persisting it.
    await redis.xadd(stream, {"event": json.dumps(created)})
    await redis.xreadgroup(worker.GROUP, "stopped", {stream: ">"})
    bad_id = await redis.xadd(stream, {"event": "{invalid"})
    await redis.xadd(stream, {"event": json.dumps(created)})
    last_id = await redis.xadd(stream, {"event": json.dumps(cancelled)})

    task = asyncio.create_task(worker.consume(redis, sessions, stream, "replacement"))
    try:
        await wait_for_drain(redis, stream, last_id)
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    async with sessions() as session:
        notifications = (await session.scalars(select(Notification))).all()
        dead_letters = (await session.scalars(select(DeadLetterEvent))).all()
    assert len(notifications) == 4
    assert {str(record.event_id) for record in notifications} == {created["event_id"], cancelled["event_id"]}
    for event in (created, cancelled):
        records = [record for record in notifications if str(record.event_id) == event["event_id"]]
        assert {(record.recipient_role, str(record.recipient_id)) for record in records} == {
            ("PATIENT", event["payload"]["patient_id"]),
            ("DOCTOR", event["payload"]["doctor_id"]),
        }
        assert {record.attempts for record in records} == ({2} if event is created else {1})
    assert [record.stream_id for record in dead_letters] == [bad_id]
    assert sum(f"event={created['event_id']}" in row.message for row in caplog.records) == 2


@pytest.mark.asyncio
async def test_database_failure_keeps_delivery_pending(notification_store):
    redis, sessions, stream = notification_store
    await worker.ensure_group(redis, stream)
    entry = await redis.xadd(stream, {"event": json.dumps(make_event())})
    response = await redis.xreadgroup(worker.GROUP, "original", {stream: ">"})

    async with sessions.begin() as session:
        await session.run_sync(lambda conn: Notification.__table__.drop(conn.connection()))
    await worker.deliver_batch(redis, sessions, stream, response[0][1])
    pending = await redis.xpending(stream, worker.GROUP)
    assert pending["pending"] == 1
    assert pending["min"] == entry
