"""
Document management endpoints.

Handles document upload, retrieval, validation, and processing.
Implements RBAC with Keycloak JWT authentication.
"""

from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import TokenUser, require_officer, require_viewer
from app.db.models import (
    ConfidenceTier,
    Document,
    DocumentStatus,
    Match,
    ProcessingJob,
    ValidationAction,
)
from app.db.session import get_db
from app.services.audit import AuditContext, get_audit_service
from app.services.minio import MinIOService, get_minio_service
from app.services.queue import JobPriority, QueueService, get_queue_service

router = APIRouter()


# ----------------------
# Pydantic Schemas
# ----------------------


class DocumentResponse(BaseModel):
    """Response model for document details."""

    id: UUID
    filename: str
    original_filename: str
    content_type: str
    file_size: int
    status: str
    created_by: str
    assigned_to: str | None
    page_count: int | None
    language: str | None
    document_type: str | None
    overall_confidence: float | None
    confidence_tier: str | None
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


class DocumentListResponse(BaseModel):
    """Response model for paginated document list."""

    documents: list[DocumentResponse]
    total: int
    skip: int
    limit: int


class UploadResponse(BaseModel):
    """Response model for document upload."""

    id: UUID
    filename: str
    status: str
    message: str


class ProcessRequest(BaseModel):
    """Request model for document processing."""

    priority: str = Field(default="normal", pattern="^(high|normal|low)$")


class ValidateRequest(BaseModel):
    """Request model for document validation."""

    action: str = Field(..., pattern="^(approve|reject|escalate)$")
    notes: str | None = None
    assigned_to: str | None = None


class CorrectionRequest(BaseModel):
    """Request model for match correction."""

    corrected_value: str
    notes: str | None = None


class DocumentStatsResponse(BaseModel):
    """Response model for document statistics."""

    total: int
    by_status: dict[str, int]
    by_confidence: dict[str, int]
    needs_review: int


# ----------------------
# Endpoints
# ----------------------


@router.post("/upload", status_code=status.HTTP_201_CREATED, response_model=UploadResponse)
async def upload_document(
    request: Request,
    file: Annotated[UploadFile, File(...)],
    user: Annotated[TokenUser, Depends(require_officer)],
    db: Annotated[AsyncSession, Depends(get_db)],
    minio: Annotated[MinIOService, Depends(get_minio_service)],
    queue: Annotated[QueueService, Depends(get_queue_service)],
    auto_process: Annotated[bool, Form()] = True,
) -> UploadResponse:
    """
    Upload a document for processing.

    - Validates file type and size
    - Stores in MinIO uploads bucket
    - Creates database record
    - Optionally queues for OCR processing

    Requires: admission_officer or administrator role
    """
    # Validate file type
    allowed_types = settings.ALLOWED_CONTENT_TYPES
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type {file.content_type} not allowed. Allowed: {list(allowed_types)}",
        )

    # Read file content
    content = await file.read()
    file_size = len(content)

    # Validate file size
    if file_size > settings.MAX_UPLOAD_SIZE:
        max_mb = settings.MAX_UPLOAD_SIZE // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size exceeds maximum allowed size of {max_mb}MB",
        )

    # Create document record
    doc = Document(
        original_filename=file.filename or "unknown",
        filename=file.filename or "unknown",
        content_type=file.content_type or "application/octet-stream",
        file_size=file_size,
        storage_bucket=MinIOService.BUCKET_UPLOADS,
        storage_key="",  # Will be updated after upload
        status=DocumentStatus.UPLOADED,
        created_by=user.sub,
    )
    db.add(doc)
    await db.flush()  # Get the ID

    # Generate storage key and upload
    storage_key = minio.generate_storage_key(doc.id, doc.original_filename)
    upload_result = minio.upload_bytes(
        bucket=MinIOService.BUCKET_UPLOADS,
        object_name=storage_key,
        data=content,
        content_type=file.content_type or "application/octet-stream",
    )

    # Update document with storage info
    doc.storage_key = storage_key
    doc.filename = storage_key.split("/")[-1]

    # Queue for processing if requested
    if auto_process:
        doc.status = DocumentStatus.QUEUED
        job = queue.enqueue(
            document_id=doc.id,
            job_type="full_pipeline",
            priority=JobPriority.NORMAL,
            payload={"storage_bucket": doc.storage_bucket, "storage_key": doc.storage_key},
        )
        # Create job record
        job_record = ProcessingJob(
            id=UUID(job.id),
            document_id=doc.id,
            job_type="full_pipeline",
            status="pending",
        )
        db.add(job_record)

    await db.commit()

    return UploadResponse(
        id=doc.id,
        filename=doc.original_filename,
        status=doc.status.value,
        message="Document uploaded successfully" + (" and queued for processing" if auto_process else ""),
    )


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    user: Annotated[TokenUser, Depends(require_viewer)],
    db: Annotated[AsyncSession, Depends(get_db)],
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    confidence_filter: Annotated[str | None, Query(alias="confidence")] = None,
    created_by: str | None = None,
) -> DocumentListResponse:
    """
    List documents with pagination and filtering.

    Requires: viewer, admission_officer, or administrator role
    """
    query = select(Document)

    # Apply filters
    if status_filter:
        try:
            status_enum = DocumentStatus(status_filter)
            query = query.where(Document.status == status_enum)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status: {status_filter}",
            )

    if confidence_filter:
        try:
            confidence_enum = ConfidenceTier(confidence_filter)
            query = query.where(Document.confidence_tier == confidence_enum)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid confidence tier: {confidence_filter}",
            )

    if created_by:
        query = query.where(Document.created_by == created_by)

    # Get total count
    count_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = count_result.scalar() or 0

    # Get paginated results
    query = query.order_by(Document.created_at.desc()).offset(skip).limit(limit)
    result = await db.execute(query)
    documents = result.scalars().all()

    return DocumentListResponse(
        documents=[
            DocumentResponse(
                id=d.id,
                filename=d.filename,
                original_filename=d.original_filename,
                content_type=d.content_type,
                file_size=d.file_size,
                status=d.status.value,
                created_by=d.created_by,
                assigned_to=d.assigned_to,
                page_count=d.page_count,
                language=d.language,
                document_type=d.document_type,
                overall_confidence=d.overall_confidence,
                confidence_tier=d.confidence_tier.value if d.confidence_tier else None,
                created_at=d.created_at.isoformat(),
                updated_at=d.updated_at.isoformat(),
            )
            for d in documents
        ],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=DocumentStatsResponse)
async def get_document_stats(
    user: Annotated[TokenUser, Depends(require_viewer)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentStatsResponse:
    """
    Get document statistics.

    Requires: viewer, admission_officer, or administrator role
    """
    # Total count
    total_result = await db.execute(select(func.count(Document.id)))
    total = total_result.scalar() or 0

    # Count by status
    status_counts = {}
    for doc_status in DocumentStatus:
        count_result = await db.execute(
            select(func.count(Document.id)).where(Document.status == doc_status)
        )
        count = count_result.scalar() or 0
        if count > 0:
            status_counts[doc_status.value] = count

    # Count by confidence tier
    confidence_counts = {}
    for tier in ConfidenceTier:
        count_result = await db.execute(
            select(func.count(Document.id)).where(Document.confidence_tier == tier)
        )
        count = count_result.scalar() or 0
        if count > 0:
            confidence_counts[tier.value] = count

    # Needs review count
    needs_review_result = await db.execute(
        select(func.count(Document.id)).where(Document.status == DocumentStatus.NEEDS_REVIEW)
    )
    needs_review = needs_review_result.scalar() or 0

    return DocumentStatsResponse(
        total=total,
        by_status=status_counts,
        by_confidence=confidence_counts,
        needs_review=needs_review,
    )


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: UUID,
    user: Annotated[TokenUser, Depends(require_viewer)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentResponse:
    """
    Get document details by ID.

    Requires: viewer, admission_officer, or administrator role
    """
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found",
        )

    return DocumentResponse(
        id=doc.id,
        filename=doc.filename,
        original_filename=doc.original_filename,
        content_type=doc.content_type,
        file_size=doc.file_size,
        status=doc.status.value,
        created_by=doc.created_by,
        assigned_to=doc.assigned_to,
        page_count=doc.page_count,
        language=doc.language,
        document_type=doc.document_type,
        overall_confidence=doc.overall_confidence,
        confidence_tier=doc.confidence_tier.value if doc.confidence_tier else None,
        created_at=doc.created_at.isoformat(),
        updated_at=doc.updated_at.isoformat(),
    )


@router.get("/{document_id}/download-url")
async def get_document_download_url(
    document_id: UUID,
    user: Annotated[TokenUser, Depends(require_viewer)],
    db: Annotated[AsyncSession, Depends(get_db)],
    minio: Annotated[MinIOService, Depends(get_minio_service)],
) -> dict:
    """
    Get presigned download URL for document.

    Requires: viewer, admission_officer, or administrator role
    """
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found",
        )

    url = minio.get_presigned_url(
        bucket=doc.storage_bucket,
        object_name=doc.storage_key,
        response_content_type=doc.content_type,
    )

    return {
        "url": url,
        "filename": doc.original_filename,
        "content_type": doc.content_type,
        "expires_in": 3600,
    }


@router.post("/{document_id}/process", response_model=dict)
async def process_document(
    document_id: UUID,
    request_body: ProcessRequest,
    user: Annotated[TokenUser, Depends(require_officer)],
    db: Annotated[AsyncSession, Depends(get_db)],
    queue: Annotated[QueueService, Depends(get_queue_service)],
) -> dict:
    """
    Queue document for processing or reprocessing.

    Requires: admission_officer or administrator role
    """
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found",
        )

    # Map priority
    priority_map = {
        "high": JobPriority.HIGH,
        "normal": JobPriority.NORMAL,
        "low": JobPriority.LOW,
    }
    priority = priority_map.get(request_body.priority, JobPriority.NORMAL)

    # Cancel any existing pending jobs
    queue.cancel_document_jobs(document_id)

    # Queue new job
    job = queue.enqueue(
        document_id=document_id,
        job_type="full_pipeline",
        priority=priority,
        payload={"storage_bucket": doc.storage_bucket, "storage_key": doc.storage_key},
    )

    # Update document status
    doc.status = DocumentStatus.QUEUED
    doc.error_message = None
    doc.error_code = None

    # Create job record
    job_record = ProcessingJob(
        id=UUID(job.id),
        document_id=document_id,
        job_type="full_pipeline",
        status="pending",
    )
    db.add(job_record)
    await db.commit()

    return {
        "message": f"Document {document_id} queued for processing",
        "job_id": job.id,
        "priority": priority.value,
    }


@router.post("/{document_id}/validate", response_model=dict)
async def validate_document(
    document_id: UUID,
    request_body: ValidateRequest,
    request: Request,
    user: Annotated[TokenUser, Depends(require_officer)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """
    Validate a document (approve, reject, or escalate).

    Requires: admission_officer or administrator role
    """
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found",
        )

    # Create audit context
    audit_context = AuditContext(
        user=user,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        trace_id=request.headers.get("x-trace-id"),
    )

    audit_service = get_audit_service(db)

    # Apply action
    action = request_body.action
    if action == "approve":
        doc.status = DocumentStatus.APPROVED
        await audit_service.log_approval(document_id, audit_context, request_body.notes)
    elif action == "reject":
        if not request_body.notes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Rejection requires notes explaining the reason",
            )
        doc.status = DocumentStatus.REJECTED
        await audit_service.log_rejection(document_id, audit_context, request_body.notes)
    elif action == "escalate":
        if not request_body.notes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Escalation requires notes",
            )
        doc.assigned_to = request_body.assigned_to
        await audit_service.log_escalation(
            document_id, audit_context, request_body.notes, request_body.assigned_to
        )

    await db.commit()

    return {
        "message": f"Document {action}d successfully",
        "document_id": str(document_id),
        "new_status": doc.status.value,
    }


@router.get("/{document_id}/matches")
async def get_document_matches(
    document_id: UUID,
    user: Annotated[TokenUser, Depends(require_viewer)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """
    Get all matches for a document.

    Requires: viewer, admission_officer, or administrator role
    """
    # Verify document exists
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found",
        )

    # Get matches
    result = await db.execute(
        select(Match).where(Match.document_id == document_id).order_by(Match.created_at)
    )
    matches = result.scalars().all()

    return {
        "document_id": str(document_id),
        "matches": [
            {
                "id": str(m.id),
                "match_type": m.match_type,
                "source_value": m.source_value,
                "matched_value": m.matched_value,
                "similarity_score": m.similarity_score,
                "combined_confidence": m.combined_confidence,
                "confidence_tier": m.confidence_tier.value,
                "is_validated": m.is_validated,
                "was_corrected": m.was_corrected,
                "corrected_value": m.corrected_value,
                "alternatives": m.alternatives,
            }
            for m in matches
        ],
        "total": len(matches),
    }


@router.post("/{document_id}/matches/{match_id}/correct")
async def correct_match(
    document_id: UUID,
    match_id: UUID,
    request_body: CorrectionRequest,
    request: Request,
    user: Annotated[TokenUser, Depends(require_officer)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """
    Correct a match value.

    Requires: admission_officer or administrator role
    """
    # Get match
    result = await db.execute(
        select(Match).where(Match.id == match_id, Match.document_id == document_id)
    )
    match = result.scalar_one_or_none()

    if not match:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match {match_id} not found for document {document_id}",
        )

    # Create audit context
    audit_context = AuditContext(
        user=user,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        trace_id=request.headers.get("x-trace-id"),
    )

    # Log correction
    audit_service = get_audit_service(db)
    await audit_service.log_correction(
        document_id=document_id,
        match_id=match_id,
        field_name=match.match_type,
        before_value=match.matched_value or match.source_value,
        after_value=request_body.corrected_value,
        context=audit_context,
        notes=request_body.notes,
    )

    # Update match
    match.was_corrected = True
    match.corrected_value = request_body.corrected_value
    match.is_validated = True
    match.validated_by = user.sub

    await db.commit()

    return {
        "message": "Match corrected successfully",
        "match_id": str(match_id),
        "original_value": match.matched_value or match.source_value,
        "corrected_value": request_body.corrected_value,
    }


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: UUID,
    user: Annotated[TokenUser, Depends(require_officer)],
    db: Annotated[AsyncSession, Depends(get_db)],
    minio: Annotated[MinIOService, Depends(get_minio_service)],
    queue: Annotated[QueueService, Depends(get_queue_service)],
) -> None:
    """
    Delete a document.

    Removes from storage and database.
    Requires: admission_officer or administrator role
    """
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found",
        )

    # Cancel pending jobs
    queue.cancel_document_jobs(document_id)

    # Delete from storage
    try:
        minio.delete_object(doc.storage_bucket, doc.storage_key)
    except Exception:
        pass  # File may already be deleted

    # Delete from database (cascade will handle related records)
    await db.delete(doc)
    await db.commit()


@router.get("/{document_id}/history")
async def get_document_history(
    document_id: UUID,
    user: Annotated[TokenUser, Depends(require_viewer)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """
    Get audit history for a document.

    Requires: viewer, admission_officer, or administrator role
    """
    # Verify document exists
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found",
        )

    # Get history
    audit_service = get_audit_service(db)
    events = await audit_service.get_document_history(document_id, limit, offset)

    return {
        "document_id": str(document_id),
        "events": [
            {
                "id": str(e.id),
                "action": e.action.value,
                "user_id": e.user_id,
                "user_email": e.user_email,
                "field_name": e.field_name,
                "before_value": e.before_value,
                "after_value": e.after_value,
                "notes": e.notes,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
        "total": len(events),
    }

