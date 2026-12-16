"""Notification API routes.

Gateway forwards the path unchanged, so every route lives under
/api/notification.
"""
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict
from redis.exceptions import RedisError
from sqlalchemy import func, select, update

from services.common.auth import require_completed_profile, require_role
from services.common.errors import AppException
from services.common.schemas import CurrentUser, PaginationResponse
from services.notification.app.models import DeadLetterEvent, Notification
from services.notification.app.worker import GROUP

router = APIRouter(prefix="/api/notification", tags=["Notification"])


@router.get("/health")
def api_health() -> dict:
    return {"status": "ok", "service": "notification"}


class NotificationLog(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: UUID
    event_type: str
    recipient_role: str
    recipient_id: UUID
    channel: str
    status: str
    attempts: int
    created_at: datetime
    sent_at: datetime | None


@router.get("/logs", response_model=PaginationResponse[NotificationLog])
async def logs(
    request: Request,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    event_type: str | None = None,
    user: CurrentUser = Depends(require_completed_profile),
):
    filters = [Notification.deleted_at.is_(None)]
    if user.role != "ADMIN":
        try:
            recipient_id = UUID(user.id)
        except ValueError as exc:
            raise AppException(401, "Định danh người dùng không hợp lệ", "INVALID_TOKEN") from exc
        filters.extend([
            Notification.recipient_id == recipient_id,
            Notification.recipient_role == user.role,
        ])
    if event_type is not None:
        filters.append(Notification.event_type == event_type)
    async with request.app.state.sessions() as session:
        total = await session.scalar(select(func.count()).select_from(Notification).where(*filters))
        items = (await session.scalars(
            select(Notification).where(*filters)
            .order_by(Notification.created_at.desc(), Notification.event_id, Notification.recipient_id)
            .offset((page - 1) * limit).limit(limit)
        )).all()
    return {"items": items, "total": total, "page": page, "limit": limit}


@router.get("/queue-health")
async def queue_health(request: Request, _: CurrentUser = Depends(require_role(["ADMIN"]))):
    state = request.app.state
    now = datetime.now(timezone.utc)
    try:
        groups = await state.redis.xinfo_groups(state.stream)
        group = next(g for g in groups if g["name"] == GROUP)
        pending = await state.redis.xpending(state.stream, GROUP)
        unread = await state.redis.xrange(state.stream, f"({group['last-delivered-id']}", count=1)
    except (RedisError, StopIteration) as exc:
        raise AppException(503, "Chưa đọc được hàng đợi thông báo", "QUEUE_UNAVAILABLE") from exc

    oldest_ids = [entry_id for entry_id in (pending["min"], unread[0][0] if unread else None) if entry_id]
    age = max(
        (now.timestamp() - int(entry_id.split("-")[0]) / 1000 for entry_id in oldest_ids),
        default=0,
    )
    async with state.sessions() as session:
        dead_letters = await session.scalar(select(func.count()).select_from(DeadLetterEvent))
        last_success = await session.scalar(select(func.max(Notification.sent_at)))
        processed = await session.scalar(
            select(func.count(func.distinct(Notification.event_id)))
            .where(Notification.sent_at >= now - timedelta(hours=1))
        )
    status = "healthy"
    if dead_letters:
        status = "failing"
    elif age > 120:
        status = "delayed"
    return {
        "events_in_queue": pending["pending"] + (group["lag"] or 0),
        "events_processed_last_hour": processed,
        "dead_letter_count": dead_letters,
        "oldest_event_age_seconds": max(0, round(age, 3)),
        "last_successful_run": last_success,
        "status": status,
    }


@router.delete("/logs/{event_id}", status_code=204)
async def delete_logs(
    event_id: UUID, request: Request, _: CurrentUser = Depends(require_role(["ADMIN"])),
):
    # Keep the uniqueness keys so Redis redelivery cannot recreate deleted logs.
    async with request.app.state.sessions.begin() as session:
        await session.execute(
            update(Notification)
            .where(Notification.event_id == event_id, Notification.deleted_at.is_(None))
            .values(deleted_at=datetime.now(timezone.utc))
        )
    return Response(status_code=204)
