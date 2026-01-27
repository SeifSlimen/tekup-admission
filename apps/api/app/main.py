"""
TEKUP Admission API - Main Application Entry Point

Central orchestrator for document processing, validation, and equivalence matching.
"""

import logging
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Environment, settings
from app.middleware.errors import ErrorHandlerMiddleware, HTTPExceptionHandler
from app.middleware.logging import RequestLoggingMiddleware
from app.middleware.trace import TraceMiddleware

# Configure structured logging
logging.basicConfig(
    level=logging.DEBUG if settings.ENVIRONMENT == Environment.DEVELOPMENT else logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan handler for startup and shutdown events."""
    # Startup
    logger.info(f"Starting {settings.APP_NAME} v{settings.VERSION}")
    logger.info(f"Environment: {settings.ENVIRONMENT.value}")

    # Initialize services (lazy loading for actual connections)
    try:
        # Verify MinIO connection
        from app.services.minio import get_minio_service

        minio = get_minio_service()
        logger.info("MinIO connection verified")
    except Exception as e:
        logger.warning(f"MinIO not available: {e}")

    try:
        # Verify Redis connection
        from app.services.queue import get_queue_service

        queue = get_queue_service()
        stats = queue.get_queue_stats()
        logger.info(f"Redis connection verified. Queue stats: {stats}")
    except Exception as e:
        logger.warning(f"Redis not available: {e}")

    yield

    # Shutdown
    logger.info(f"Shutting down {settings.APP_NAME}...")


# Create FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    description="""
## AI-Based Admission and Academic Equivalence Processing System

This API provides endpoints for:
- **Document Upload & Processing**: Upload academic documents for OCR extraction
- **AI-Powered Matching**: Semantic matching of courses and credentials
- **Human-in-the-Loop Validation**: Review and correct AI suggestions
- **Audit Trail**: Complete audit logging for compliance

### Authentication
All endpoints require JWT authentication via Keycloak.

### Roles
- `viewer`: Read-only access
- `admission_officer`: Document processing and validation
- `administrator`: Full system access
    """,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs" if settings.ENVIRONMENT != Environment.PRODUCTION else None,
    redoc_url="/redoc" if settings.ENVIRONMENT != Environment.PRODUCTION else None,
    lifespan=lifespan,
)

# Add middleware (order matters - first added is outermost)
# 1. Error handler (catches all exceptions)
app.add_middleware(ErrorHandlerMiddleware)

# 2. Request logging
app.add_middleware(RequestLoggingMiddleware)

# 3. Trace ID propagation
app.add_middleware(TraceMiddleware)

# 4. CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Trace-ID"],
)

# Add HTTP exception handler
app.add_exception_handler(HTTPException, HTTPExceptionHandler.handle)


@app.get("/health", tags=["Health"])
async def health_check() -> dict:
    """Health check endpoint for container orchestration."""
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.VERSION,
        "environment": settings.ENVIRONMENT.value,
    }


@app.get("/health/ready", tags=["Health"])
async def readiness_check() -> dict:
    """Readiness check - verifies all dependencies are available."""
    checks = {
        "database": False,
        "redis": False,
        "minio": False,
    }

    # Check database
    try:
        from sqlalchemy import text

        from app.db.session import async_engine

        async with async_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            checks["database"] = True
    except Exception:
        pass

    # Check Redis
    try:
        from app.services.queue import get_queue_service

        queue = get_queue_service()
        queue.redis.ping()
        checks["redis"] = True
    except Exception:
        pass

    # Check MinIO
    try:
        from app.services.minio import get_minio_service

        minio = get_minio_service()
        minio.client.bucket_exists("uploads")
        checks["minio"] = True
    except Exception:
        pass

    all_healthy = all(checks.values())
    return {
        "status": "ready" if all_healthy else "degraded",
        "checks": checks,
    }


@app.get("/", tags=["Root"])
async def root() -> dict:
    """Root endpoint with API information."""
    return {
        "name": settings.APP_NAME,
        "version": settings.VERSION,
        "description": "AI-Based Admission and Academic Equivalence Processing System",
        "docs": "/docs",
        "health": "/health",
        "api": settings.API_V1_STR,
    }


# Include API router
app.include_router(api_router, prefix=settings.API_V1_STR)

