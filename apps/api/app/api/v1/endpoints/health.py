"""
Health check endpoints for monitoring and orchestration.
"""

from fastapi import APIRouter

router = APIRouter()


@router.get("")
async def health_check() -> dict:
    """
    Detailed health check endpoint.

    Returns service health status including dependencies.
    """
    # TODO: Add actual health checks for PostgreSQL, Redis, MinIO
    return {
        "status": "healthy",
        "checks": {
            "database": "healthy",
            "redis": "healthy",
            "minio": "healthy",
        },
    }


@router.get("/ready")
async def readiness_check() -> dict:
    """
    Readiness check for Kubernetes/Docker.

    Returns whether the service is ready to accept traffic.
    """
    return {"ready": True}


@router.get("/live")
async def liveness_check() -> dict:
    """
    Liveness check for Kubernetes/Docker.

    Returns whether the service is alive.
    """
    return {"alive": True}
