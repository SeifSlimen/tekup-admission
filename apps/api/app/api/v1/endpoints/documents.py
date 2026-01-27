"""
Document management endpoints.

Handles document upload, retrieval, and OCR processing requests.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, UploadFile, File, HTTPException, status

router = APIRouter()


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    application_id: UUID | None = None,
) -> dict:
    """
    Upload a document for processing.

    - Validates file type (PDF, PNG, JPG, JPEG)
    - Stores in MinIO
    - Queues for OCR processing
    """
    # Validate file type
    allowed_types = ["application/pdf", "image/png", "image/jpeg"]
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type {file.content_type} not allowed. Allowed: {allowed_types}",
        )

    # TODO: Implement actual upload logic
    # 1. Store file in MinIO
    # 2. Create document record in database
    # 3. Queue for OCR processing

    return {
        "message": "Document uploaded successfully",
        "filename": file.filename,
        "content_type": file.content_type,
        "status": "queued_for_processing",
    }


@router.get("")
async def list_documents(
    skip: int = 0,
    limit: int = 20,
    application_id: UUID | None = None,
) -> dict:
    """
    List documents with pagination.

    Optionally filter by application_id.
    """
    # TODO: Implement actual database query
    return {
        "documents": [],
        "total": 0,
        "skip": skip,
        "limit": limit,
    }


@router.get("/{document_id}")
async def get_document(document_id: UUID) -> dict:
    """
    Get document details by ID.

    Returns document metadata and OCR results if available.
    """
    # TODO: Implement actual database query
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Document {document_id} not found",
    )


@router.post("/{document_id}/reprocess")
async def reprocess_document(document_id: UUID) -> dict:
    """
    Queue document for re-processing.

    Useful after OCR model updates or for manual retry.
    """
    # TODO: Implement reprocessing logic
    return {
        "message": f"Document {document_id} queued for reprocessing",
        "status": "queued",
    }


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: UUID) -> None:
    """
    Delete a document.

    Removes from storage and database.
    """
    # TODO: Implement deletion logic
    pass
