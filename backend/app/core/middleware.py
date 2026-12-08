"""Security headers and request correlation ID middleware."""

from contextvars import ContextVar
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

_request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    """Return the correlation ID for the current request."""
    return _request_id_ctx.get()


class SecurityAndCorrelationMiddleware(BaseHTTPMiddleware):
    """Attach X-Request-ID correlation header and defensive HTTP security headers."""

    async def dispatch(self, request: Request, call_next: object) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token = _request_id_ctx.set(req_id)
        try:
            response: Response = await call_next(request)  # type: ignore[operator]
        finally:
            _request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        return response
