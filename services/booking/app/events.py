"""Move committed booking events to Redis with at-least-once delivery."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from uuid import uuid4

from redis.exceptions import RedisError
from sqlalchemy import delete, insert, select, text
from sqlalchemy.exc import SQLAlchemyError

from services.booking.app.models import outbox

logger = logging.getLogger("uvicorn.error").getChild("booking.outbox")


async def enqueue(db, appointment, event_type: str, request_id: str) -> None:
    snapshot = appointment["snapshot"]
    payload = {key: str(appointment[key]) for key in ("patient_id", "doctor_id", "slot_id", "status")}
    payload["appointment_id"] = str(appointment["id"])
    payload.update(snapshot)
    if event_type == "appointment.cancelled":
        payload["cancel_reason"] = appointment["cancel_reason"]
    await db.execute(insert(outbox).values(event={
        "event_id": str(uuid4()),
        "event_type": event_type,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id,
        "payload": payload,
    }))


async def relay_events(sessions, redis, stream: str, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            record = None
            async with sessions.begin() as db:
                # Serialize relays across Booking replicas. This transaction releases the lock on exit.
                leader = await db.scalar(text("SELECT pg_try_advisory_xact_lock(72025)"))
                if leader:
                    result = await db.execute(select(outbox).order_by(outbox.c.sequence).limit(1))
                    record = result.mappings().first()
                    if record:
                        event = record["event"]
                        await redis.xadd(stream, {"event": json.dumps(event, ensure_ascii=False)})
                        await db.execute(delete(outbox).where(outbox.c.sequence == record["sequence"]))
            if record:
                logger.info("request_id=%s published %s", event["request_id"], event["event_type"])
                continue
        except (RedisError, SQLAlchemyError, OSError) as exc:
            logger.warning("Outbox relay will retry: %s", type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=0.5)
        except TimeoutError:
            pass
