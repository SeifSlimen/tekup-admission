"""
AI Worker API Router - Aggregates all endpoint modules.
"""

from fastapi import APIRouter

from app.api.endpoints import ocr, embeddings, matching

api_router = APIRouter()

api_router.include_router(
    ocr.router,
    prefix="/ocr",
    tags=["OCR"],
)

api_router.include_router(
    embeddings.router,
    prefix="/embeddings",
    tags=["Embeddings"],
)

api_router.include_router(
    matching.router,
    prefix="/matching",
    tags=["Matching"],
)
