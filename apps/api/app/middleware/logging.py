"""Request logging middleware for structured logging.

Logs request/response details with timing and trace correlation.
"""

import logging
import time
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.middleware.trace import get_trace_id

logger = logging.getLogger(__name__)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Middleware that logs structured request and response information.

    Includes:
    - Request method, path, query params
    - Response status code
    - Request duration in milliseconds
    - Trace ID for correlation
    - User agent and client IP
    """

    # Paths to exclude from logging
    EXCLUDE_PATHS = {"/health", "/health/ready", "/health/live", "/metrics"}

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request with logging."""
        # Skip logging for health checks
        if request.url.path in self.EXCLUDE_PATHS:
            return await call_next(request)

        # Record start time
        start_time = time.perf_counter()

        # Extract request info
        method = request.method
        path = request.url.path
        query = str(request.query_params) if request.query_params else ""
        client_ip = request.client.host if request.client else "unknown"
        user_agent = request.headers.get("user-agent", "")[:100]
        trace_id = get_trace_id()

        # Log request
        logger.info(
            "Request started",
            extra={
                "event": "request_started",
                "trace_id": trace_id,
                "method": method,
                "path": path,
                "query": query,
                "client_ip": client_ip,
                "user_agent": user_agent,
            },
        )

        # Process request
        response = await call_next(request)

        # Calculate duration
        duration_ms = (time.perf_counter() - start_time) * 1000

        # Determine log level based on status
        status_code = response.status_code
        if status_code >= 500:
            log_level = logging.ERROR
        elif status_code >= 400:
            log_level = logging.WARNING
        else:
            log_level = logging.INFO

        # Log response
        logger.log(
            log_level,
            f"{method} {path} {status_code} {duration_ms:.2f}ms",
            extra={
                "event": "request_completed",
                "trace_id": trace_id,
                "method": method,
                "path": path,
                "status_code": status_code,
                "duration_ms": round(duration_ms, 2),
                "client_ip": client_ip,
            },
        )

        return response
