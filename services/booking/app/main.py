"""Application entry point."""
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from prometheus_fastapi_instrumentator import Instrumentator

from services.booking.app.api.health import router as health_router
from services.booking.app.routers.booking import router as booking_router
from services.common.errors import AppException, app_exception_handler, validation_exception_handler
from services.common.middleware import RequestIDMiddleware

# Buckets tuỳ chỉnh theo cam kết SLO (docs/architecture.md mục 8.2).
CUSTOM_PROMETHEUS_BUCKETS = (0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 1.0, 2.0)

SERVICE_PREFIX = os.getenv("SERVICE_PREFIX", "")


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(timeout=2.0) as client:
        app.state.http = client
        yield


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
