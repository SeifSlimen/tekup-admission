"""
TEKUP Admission AI Worker - Main Application Entry Point

This service can run in two modes:
1. API mode (default): FastAPI server for health checks and manual triggers
2. Worker mode: Redis consumer loop for processing OCR jobs

Run with: python -m app.worker for worker mode
Run with: uvicorn app.main:app for API mode
"""

import argparse
import asyncio
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings


# Worker instance for API to check status
_worker_instance = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan handler for startup and shutdown events."""
    # Startup
    print(f"Starting {settings.PROJECT_NAME} (API mode)...")

    # Note: In API mode, we don't pre-load models
    # Worker mode loads them via app.worker

    yield

    # Shutdown
    print(f"Shutting down {settings.PROJECT_NAME}...")


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="AI/ML Processing Worker for TEKUP Admission System",
    version=settings.VERSION,
    openapi_url="/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Health"])
async def health_check() -> dict:
    """Health check endpoint for container orchestration."""
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "environment": settings.ENVIRONMENT.value,
        "worker_id": settings.WORKER_ID,
        "models": {
            "ocr": "paddleocr",
            "embeddings": settings.EMBEDDING_MODEL,
        },
    }


@app.get("/", tags=["Root"])
async def root() -> dict:
    """Root endpoint with service information."""
    return {
        "name": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "mode": "api",
        "docs": "/docs",
        "health": "/health",
    }


# Import and include routers
from app.api.router import api_router

app.include_router(api_router)


def run_worker() -> None:
    """Run the worker in consumer mode."""
    from app.worker import main as worker_main
    asyncio.run(worker_main())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TEKUP AI Worker")
    parser.add_argument(
        "--mode",
        choices=["api", "worker"],
        default="worker",
        help="Run mode: api (FastAPI server) or worker (Redis consumer)",
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="API host (api mode only)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8001,
        help="API port (api mode only)",
    )

    args = parser.parse_args()

    if args.mode == "worker":
        run_worker()
    else:
        import uvicorn
        uvicorn.run(
            "app.main:app",
            host=args.host,
            port=args.port,
            reload=settings.DEBUG,
        )
