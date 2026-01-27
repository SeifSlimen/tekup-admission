"""Error handling middleware for structured error responses.

Provides consistent error formatting and logging for all exceptions.
"""

import logging
import traceback

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.middleware.trace import get_trace_id

logger = logging.getLogger(__name__)


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    """Middleware that handles uncaught exceptions.

    Provides:
    - Structured error response format
    - Error logging with trace ID
    - Stack trace capture for debugging
    - Safe error messages in production
    """

    async def dispatch(self, request: Request, call_next):
        """Process request with error handling."""
        try:
            return await call_next(request)
        except Exception as exc:
            return await self._handle_exception(request, exc)

    async def _handle_exception(
        self,
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        """Handle exception and return structured error response."""
        trace_id = get_trace_id()

        # Log the full exception
        logger.exception(
            f"Unhandled exception: {type(exc).__name__}: {exc}",
            extra={
                "event": "unhandled_exception",
                "trace_id": trace_id,
                "method": request.method,
                "path": request.url.path,
                "exception_type": type(exc).__name__,
                "exception_message": str(exc),
            },
        )

        # Build error response
        error_response = {
            "error": {
                "type": "internal_server_error",
                "message": "An unexpected error occurred",
                "trace_id": trace_id,
            }
        }

        # In development, include more details
        from app.core.config import settings, Environment

        if settings.ENVIRONMENT == Environment.DEVELOPMENT:
            error_response["error"]["detail"] = str(exc)
            error_response["error"]["exception_type"] = type(exc).__name__
            error_response["error"]["traceback"] = traceback.format_exc().split("\n")

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_response,
            headers={"X-Trace-ID": trace_id},
        )


class HTTPExceptionHandler:
    """Handler for HTTP exceptions with structured responses."""

    @staticmethod
    async def handle(request: Request, exc) -> JSONResponse:
        """Handle HTTP exception with structured response."""
        trace_id = get_trace_id()

        # Log warning for client errors, error for server errors
        if exc.status_code >= 500:
            logger.error(
                f"HTTP {exc.status_code}: {exc.detail}",
                extra={
                    "event": "http_error",
                    "trace_id": trace_id,
                    "status_code": exc.status_code,
                    "detail": exc.detail,
                },
            )
        elif exc.status_code >= 400:
            logger.warning(
                f"HTTP {exc.status_code}: {exc.detail}",
                extra={
                    "event": "http_error",
                    "trace_id": trace_id,
                    "status_code": exc.status_code,
                    "detail": exc.detail,
                },
            )

        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "type": _status_to_error_type(exc.status_code),
                    "message": exc.detail,
                    "trace_id": trace_id,
                }
            },
            headers={"X-Trace-ID": trace_id},
        )


def _status_to_error_type(status_code: int) -> str:
    """Convert HTTP status code to error type string."""
    error_types = {
        400: "bad_request",
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        409: "conflict",
        413: "payload_too_large",
        422: "validation_error",
        429: "rate_limited",
        500: "internal_server_error",
        502: "bad_gateway",
        503: "service_unavailable",
    }
    return error_types.get(status_code, "error")
