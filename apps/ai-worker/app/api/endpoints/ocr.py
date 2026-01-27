"""
OCR processing endpoints.

Handles document OCR extraction using PaddleOCR.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, UploadFile, File, HTTPException, status
from pydantic import BaseModel

router = APIRouter()


class OCRResult(BaseModel):
    """OCR extraction result."""

    text: str
    confidence: float
    bounding_box: List[List[float]] | None = None


class OCRResponse(BaseModel):
    """Full OCR response for a document."""

    document_id: str | None
    page_count: int
    results: List[OCRResult]
    structured_data: dict | None = None
    processing_time_ms: float


@router.post("/extract", response_model=OCRResponse)
async def extract_text(
    file: UploadFile = File(...),
    document_id: str | None = None,
    language: str = "en",
) -> OCRResponse:
    """
    Extract text from an uploaded document using PaddleOCR.

    Supports:
    - PDF files (multi-page)
    - PNG, JPG, JPEG images

    Returns structured text with confidence scores and bounding boxes.
    """
    # Validate file type
    allowed_types = ["application/pdf", "image/png", "image/jpeg"]
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type {file.content_type} not allowed",
        )

    # Validate language
    allowed_languages = ["en", "fr"]
    if language not in allowed_languages:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Language {language} not supported. Allowed: {allowed_languages}",
        )

    # TODO: Implement actual OCR extraction
    # 1. Read file content
    # 2. Convert PDF to images if needed
    # 3. Run PaddleOCR
    # 4. Parse and structure results

    return OCRResponse(
        document_id=document_id,
        page_count=1,
        results=[],
        structured_data=None,
        processing_time_ms=0.0,
    )


@router.post("/extract-from-storage")
async def extract_from_storage(
    document_id: UUID,
    storage_path: str,
    language: str = "en",
) -> OCRResponse:
    """
    Extract text from a document stored in MinIO.

    Called by the API service after document upload.
    """
    # TODO: Implement MinIO retrieval and OCR
    return OCRResponse(
        document_id=str(document_id),
        page_count=1,
        results=[],
        structured_data=None,
        processing_time_ms=0.0,
    )


@router.post("/extract-structured")
async def extract_structured(
    file: UploadFile = File(...),
    document_type: str = "transcript",
) -> dict:
    """
    Extract structured data from a document.

    Uses PP-Structure for table and layout detection.

    Document types:
    - transcript: Academic transcript with grades
    - diploma: Degree certificate
    - identity: ID document
    """
    # TODO: Implement structured extraction
    return {
        "document_type": document_type,
        "fields": {},
        "tables": [],
        "confidence": 0.0,
    }
