"""
API v1 Router - Aggregates all route modules.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    applications,
    auth,
    corrections,
    curriculum,
    documents,
    health,
    matching,
)

api_router = APIRouter()

api_router.include_router(
    health.router,
    prefix="/health",
    tags=["Health"],
)

api_router.include_router(
    auth.router,
    prefix="/auth",
    tags=["Authentication"],
)

api_router.include_router(
    documents.router,
    prefix="/documents",
    tags=["Documents"],
)

api_router.include_router(
    applications.router,
    prefix="/applications",
    tags=["Applications"],
)

api_router.include_router(
    matching.router,
    prefix="/matching",
    tags=["Matching"],
)

api_router.include_router(
    curriculum.router,
    prefix="/curriculum",
    tags=["Curriculum"],
)

api_router.include_router(
    corrections.router,
    prefix="/corrections",
    tags=["Corrections"],
)

api_router.include_router(
    admin.router,
    prefix="/admin",
    tags=["Admin"],
)

