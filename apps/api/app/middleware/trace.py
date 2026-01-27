"""Trace ID middleware for request correlation.

Generates or propagates trace IDs for distributed tracing.
"""

import uuid
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# Context variable for trace ID
trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")


def get_trace_id() -> str:
    """Get current trace ID from context."""
    return trace_id_var.get()


class TraceMiddleware(BaseHTTPMiddleware):
    """Middleware that adds trace ID to each request.

    Propagates X-Trace-ID header if present, otherwise generates new UUID.
    Sets trace ID in context variable for use in logging.
    """

    TRACE_HEADER = "X-Trace-ID"

    async def dispatch(self, request: Request, call_next) -> Response:
        """Process request with trace ID."""
        # Get or generate trace ID
        trace_id = request.headers.get(self.TRACE_HEADER)
        if not trace_id:
            trace_id = str(uuid.uuid4())

        # Set in context
        token = trace_id_var.set(trace_id)

        # Store in request state for access in handlers
        request.state.trace_id = trace_id

        try:
            response = await call_next(request)
            # Add trace ID to response headers
            response.headers[self.TRACE_HEADER] = trace_id
            return response
        finally:
            trace_id_var.reset(token)
