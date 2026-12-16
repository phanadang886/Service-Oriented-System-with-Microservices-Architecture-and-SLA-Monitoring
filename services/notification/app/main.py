"""Application entry point."""
import asyncio
import os
import socket
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from prometheus_fastapi_instrumentator import Instrumentator
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from services.common.errors import AppException, app_exception_handler, validation_exception_handler
from services.common.middleware import RequestIDMiddleware
from services.notification.app.api.health import router as health_router
from services.notification.app.routers.notification import router as notification_router
from services.notification.app.worker import consume

# Buckets tuỳ chỉnh theo cam kết SLO (docs/architecture.md mục 8.2).
CUSTOM_PROMETHEUS_BUCKETS = (0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 1.0, 2.0)

SERVICE_PREFIX = os.getenv("SERVICE_PREFIX", "")


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_url = os.getenv("NOTIFICATION_DATABASE_URL") or os.environ["NOTIFICATION_DB_URL"]
    engine = create_async_engine(database_url, pool_pre_ping=True)
    redis = Redis.from_url(
        os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        decode_responses=True,
        encoding_errors="surrogateescape",
        socket_timeout=5,
    )
    app.state.sessions = async_sessionmaker(engine)
    app.state.redis = redis
    app.state.stream = os.getenv("BOOKING_EVENTS_STREAM", "appointment_events")
    worker = asyncio.create_task(
        consume(redis, app.state.sessions, app.state.stream, socket.gethostname()),
    )
    try:
        yield
    finally:
        worker.cancel()
        try:
            with suppress(asyncio.CancelledError):
                await worker
        finally:
            await redis.aclose()
            await engine.dispose()


app = FastAPI(
    title=os.getenv("SERVICE_NAME", "notification"),
    version="0.0.1",
    root_path=SERVICE_PREFIX,
    lifespan=lifespan,
)
app.add_middleware(RequestIDMiddleware)
app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)

instrumentator = Instrumentator(
    should_group_status_codes=False,
    excluded_handlers=["/metrics", "/health"],
)
instrumentator.instrument(
    app,
    metric_namespace="notification_service",
    latency_lowr_buckets=CUSTOM_PROMETHEUS_BUCKETS,
)
instrumentator.expose(app, endpoint="/metrics")

app.include_router(health_router)
app.include_router(notification_router)
