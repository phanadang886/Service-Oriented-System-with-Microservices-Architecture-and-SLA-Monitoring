import uuid
import logging
import re
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("uvicorn.error").getChild("request")
REQUEST_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}")


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", "")
        if not REQUEST_ID.fullmatch(request_id):
            request_id = str(uuid.uuid4())

        request.state.request_id = request_id

        # Ghi log kèm Request ID
        logger.info("request_id=%s %s %s", request_id, request.method, request.url.path)

        response: Response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
