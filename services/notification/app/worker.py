"""Consume Booking events through a Redis Streams consumer group."""
import asyncio
import json
import logging
from datetime import datetime, timezone
from time import monotonic
from typing import Literal
from uuid import UUID

from prometheus_client import Counter, Gauge, Histogram
from pydantic import AwareDatetime, BaseModel, StringConstraints, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError, ResponseError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from typing_extensions import Annotated

from services.notification.app.models import DeadLetterEvent, Notification

logger = logging.getLogger("uvicorn.error").getChild("notification")
GROUP = "notification"
RETRY_IDLE_MS = 30_000
BATCH_SIZE = 10

FRESHNESS = Histogram(
    "notification_freshness_seconds",
    "Time from appointment event to notification persistence",
    buckets=(0.1, 0.2, 0.4, 1, 5, 10, 30, 60, 120),
)
OUTCOMES = Counter("notification_events", "Final outcomes of stream deliveries", ["outcome"])
REDIS_QUEUE = Gauge(
    "redis_queue_length",
    "Stream entries still waiting for Notification (pending + undelivered)",
)
QUEUE_SAMPLE_SECONDS = 5.0

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]


class AppointmentPayload(BaseModel):
    patient_id: UUID
    doctor_id: UUID
    doctor_user_id: UUID | None = None
    doctor_name: NonEmpty
    department_name: NonEmpty
    start_time: AwareDatetime


class AppointmentEvent(BaseModel):
    event_id: UUID
    event_type: Literal["appointment.created", "appointment.cancelled", "appointment.rescheduled"]
    occurred_at: AwareDatetime
    payload: AppointmentPayload


def parse_event(fields: dict[str, str]) -> AppointmentEvent:
    for key, value in fields.items():
        key.encode("utf-8")
        value.encode("utf-8")
    for key in ("event", "data"):
        if key in fields:
            return AppointmentEvent.model_validate_json(fields[key])
    return AppointmentEvent.model_validate({**fields, "payload": json.loads(fields.get("payload", "null"))})


def queue_length(pending: int | None, lag: int | None) -> int:
    # Redis reports lag as -1 when it cannot compute it; treat that as unknown.
    return max(0, pending or 0) + max(0, lag or 0)


def record_queue_length(pending: int | None, lag: int | None) -> int:
    value = queue_length(pending, lag)
    REDIS_QUEUE.set(value)
    return value


async def refresh_queue_length(redis: Redis, stream: str) -> int:
    try:
        groups = await redis.xinfo_groups(stream)
    except ResponseError:
        # The stream does not exist until the first event is published.
        return record_queue_length(0, 0)
    group = next((item for item in groups if item["name"] == GROUP), None)
    if group is None:
        return record_queue_length(0, 0)
    return record_queue_length(group.get("pending"), group.get("lag"))


async def ensure_group(redis: Redis, stream: str) -> None:
    try:
        await redis.xgroup_create(stream, GROUP, id="0-0", mkstream=True)
    except ResponseError as exc:
        if not str(exc).startswith("BUSYGROUP"):
            raise


async def process_delivery(redis, sessions, stream, stream_id, fields, attempts=1):
    try:
        event = parse_event(fields)
    except ValidationError as exc:
        reason = ", ".join(
            f"{'.'.join(map(str, error['loc'])) or 'event'}: {error['type']}"
            for error in exc.errors(include_input=False, include_context=False, include_url=False)
        )
        await dead_letter(redis, sessions, stream, stream_id, reason)
        return
    except (json.JSONDecodeError, UnicodeError):
        await dead_letter(redis, sessions, stream, stream_id, "invalid payload JSON")
        return

    now = datetime.now(timezone.utc)
    payload = event.payload
    recipients = [
        (payload.patient_id, "PATIENT"),
        (payload.doctor_user_id or payload.doctor_id, "DOCTOR"),
    ]
    async with sessions.begin() as session:
        statement = insert(Notification).values([
            dict(
                event_id=event.event_id,
                event_type=event.event_type,
                recipient_id=recipient_id,
                recipient_role=role,
                channel="log",
                status="SENT",
                attempts=attempts,
                created_at=event.occurred_at,
                sent_at=now,
            )
            for recipient_id, role in recipients
        ])
        inserted = (await session.execute(statement.on_conflict_do_nothing(
            index_elements=["event_id", "recipient_id"],
        ).returning(Notification.recipient_role))).scalars().all()

    for role in inserted:
        action = {
            "appointment.created": "Đã xác nhận",
            "appointment.cancelled": "Đã hủy",
            "appointment.rescheduled": "Đã đổi lịch",
        }[event.event_type]
        logger.info(
            "event=%s recipient=%s %s lịch khám với %s | khoa %s | %s",
            event.event_id, role, action, payload.doctor_name, payload.department_name,
            payload.start_time.isoformat(),
        )
    if inserted:
        FRESHNESS.observe(max(0, (datetime.now(timezone.utc) - event.occurred_at).total_seconds()))
    await acknowledge(redis, stream, stream_id)
    OUTCOMES.labels("sent" if inserted else "duplicate").inc()


async def dead_letter(redis, sessions, stream, stream_id, reason):
    async with sessions.begin() as session:
        statement = insert(DeadLetterEvent).values(
            stream_id=stream_id, reason=reason, created_at=datetime.now(timezone.utc),
        )
        await session.execute(statement.on_conflict_do_nothing(index_elements=["stream_id"]))
    await acknowledge(redis, stream, stream_id)
    OUTCOMES.labels("dead_letter").inc()
    logger.warning("Dead-letter stream entry %s: %s", stream_id, reason)


async def acknowledge(redis, stream, stream_id):
    # Notification is the only consumer group of this dedicated stream.
    async with redis.pipeline(transaction=True) as pipe:
        await pipe.xack(stream, GROUP, stream_id).xdel(stream, stream_id).execute()


async def deliver_batch(redis, sessions, stream, messages, reclaimed=False):
    for stream_id, fields in messages:
        try:
            attempts = 1
            if reclaimed:
                pending = await redis.xpending_range(stream, GROUP, stream_id, stream_id, 1)
                if not pending:
                    continue
                attempts = pending[0]["times_delivered"]
            await process_delivery(redis, sessions, stream, stream_id, fields, attempts)
        except SQLAlchemyError as exc:
            # The pending entry is eligible for another attempt after RETRY_IDLE_MS.
            logger.warning("Could not persist stream entry %s (%s)", stream_id, type(exc).__name__)


async def consume(redis: Redis, sessions, stream: str, consumer: str) -> None:
    cursor = "0-0"
    next_claim = 0.0
    next_sample = 0.0
    group_ready = False
    while True:
        try:
            if not group_ready:
                await ensure_group(redis, stream)
                group_ready = True
            if monotonic() >= next_sample:
                await refresh_queue_length(redis, stream)
                next_sample = monotonic() + QUEUE_SAMPLE_SECONDS
            if monotonic() >= next_claim:
                cursor, messages, _ = await redis.xautoclaim(
                    stream, GROUP, consumer, RETRY_IDLE_MS, start_id=cursor, count=BATCH_SIZE,
                )
                await deliver_batch(redis, sessions, stream, messages, reclaimed=True)
                if cursor == "0-0":
                    next_claim = monotonic() + 2
            response = await redis.xreadgroup(
                GROUP, consumer, {stream: ">"}, count=BATCH_SIZE, block=1000,
            )
            for _, messages in response:
                await deliver_batch(redis, sessions, stream, messages)
        except RedisError as exc:
            group_ready = False
            logger.warning("Notification stream unavailable (%s)", type(exc).__name__)
            await asyncio.sleep(2)
