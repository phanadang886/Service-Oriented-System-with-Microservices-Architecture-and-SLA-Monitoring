"""Application entry point."""
import asyncio
import logging
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from prometheus_fastapi_instrumentator import Instrumentator
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

from services.booking.app.api.health import router as health_router
from services.booking.app.database import engine, sessions
from services.booking.app.events import relay_events
from services.booking.app.routers.booking import router as booking_router
from services.booking.app.routers.ratings import router as ratings_router
from services.booking.app.routers.reception import router as reception_router
from services.common.errors import AppException, app_exception_handler, validation_exception_handler
from services.common.middleware import RequestIDMiddleware

# Buckets tuỳ chỉnh theo cam kết SLO (docs/architecture.md mục 8.2).
CUSTOM_PROMETHEUS_BUCKETS = (0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 1.0, 2.0)

SERVICE_PREFIX = os.getenv("SERVICE_PREFIX", "")
logger = logging.getLogger("uvicorn.error").getChild("booking")


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop = asyncio.Event()
    async with httpx.AsyncClient(timeout=2.0) as client, Redis.from_url(
        os.getenv("REDIS_URL", "redis://redis:6379/0"), socket_connect_timeout=1,
        socket_timeout=1, retry=Retry(NoBackoff(), 0),
    ) as redis:
        app.state.http = client
        relay = asyncio.create_task(relay_events(sessions, redis, os.getenv("BOOKING_EVENTS_STREAM", "appointment_events"), stop))
        try:
            yield
        finally:
            stop.set()
            try:
                await asyncio.wait_for(relay, timeout=5)
            except TimeoutError:
                pass
            finally:
                try:
                    await asyncio.wait_for(engine.dispose(), timeout=4)
                except TimeoutError:
                    logger.warning("Booking database pool cleanup timed out")


app = FastAPI(
    title=os.getenv("SERVICE_NAME", "booking"),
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
    metric_namespace="booking_service",
    latency_lowr_buckets=CUSTOM_PROMETHEUS_BUCKETS,
)
instrumentator.expose(app, endpoint="/metrics")

app.include_router(health_router)
app.include_router(booking_router)
app.include_router(ratings_router)
app.include_router(reception_router)
