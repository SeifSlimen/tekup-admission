"""
Application management endpoints.

Handles admission application (document) CRUD operations.
In this system, a Document IS the application - we don't have a separate applications table.
This module provides a higher-level abstraction for managing documents as applications.
"""

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.db.models import (
    Document,
    DocumentStatus,
    Match,
    ConfidenceTier,
    Extraction,
    ValidationEvent,
    ValidationAction,
)
from app.core.deps import get_current_user, RequireRole


router = APIRouter()


# ===================
# Pydantic Schemas
# ===================


class ApplicationSummary(BaseModel):
    """Summary view of an application."""

    id: UUID
    filename: str
    original_filename: str
    status: str
    confidence_tier: Optional[str] = None
    overall_confidence: Optional[float] = None
    created_at: datetime
    created_by: str
    assigned_to: Optional[str] = None
    document_type: Optional[str] = None
    page_count: Optional[int] = None
    match_count: int = 0
    needs_review: bool = False

    class Config:
        from_attributes = True


class ApplicationListResponse(BaseModel):
    """Paginated list of applications."""

    applications: List[ApplicationSummary]
    total: int
    skip: int
    limit: int
    has_more: bool


class MatchSummary(BaseModel):
    """Summary of a match within an application."""

    id: UUID
    match_type: str
    source_value: str
    matched_value: Optional[str] = None
    similarity_score: float
    combined_confidence: float
    confidence_tier: str
    is_validated: bool = False
    was_corrected: bool = False
    alternatives_count: int = 0


class ExtractionSummary(BaseModel):
    """Summary of an extraction."""

    id: UUID
    field_type: str
    field_value: str
    normalized_value: Optional[str] = None
    page_number: Optional[int] = None
    bounding_box: Optional[dict] = None
    ocr_confidence: float


class ApplicationDetail(BaseModel):
    """Detailed view of an application with matches and extractions."""

    id: UUID
    filename: str
    original_filename: str
    content_type: str
    file_size: int
    storage_bucket: str
    storage_key: str
    status: str
    confidence_tier: Optional[str] = None
    overall_confidence: Optional[float] = None
    created_at: datetime
    updated_at: datetime
    created_by: str
    assigned_to: Optional[str] = None
    document_type: Optional[str] = None
    page_count: Optional[int] = None
    language: Optional[str] = None
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    extractions: List[ExtractionSummary] = []
    matches: List[MatchSummary] = []

    class Config:
        from_attributes = True


class ApplicationUpdate(BaseModel):
    """Request to update application fields."""

    assigned_to: Optional[str] = None
    document_type: Optional[str] = None
    status: Optional[str] = None
    notes: Optional[str] = None


class ValidationRequest(BaseModel):
    """Request to validate an application."""

    approved: bool
    notes: Optional[str] = None
    corrected_matches: Optional[List[dict]] = Field(
        None, description="List of match corrections: {match_id, corrected_value, corrected_reference_id}"
    )


class ValidationResponse(BaseModel):
    """Response after validation."""

    id: UUID
    validated: bool
    new_status: str
    notes: Optional[str] = None
    corrections_count: int = 0


# ===================
# Endpoints
# ===================


@router.get("", response_model=ApplicationListResponse)
async def list_applications(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    confidence_tier: Optional[str] = Query(None, description="Filter by confidence tier: high, medium, low"),
    assigned_to: Optional[str] = Query(None, description="Filter by assigned user"),
    created_by: Optional[str] = Query(None, description="Filter by creator"),
    needs_review: Optional[bool] = Query(None, description="Filter by needs_review status"),
    search: Optional[str] = Query(None, description="Search in filename"),
    session: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
) -> ApplicationListResponse:
    """
    List applications with pagination and filtering.

    Supports filtering by status, confidence tier, and assignment.
    """
    # Build query
    query = select(Document).options(
        selectinload(Document.matches)
    )

    # Apply filters
    filters = []

    if status_filter:
        try:
            doc_status = DocumentStatus(status_filter)
            filters.append(Document.status == doc_status)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status: {status_filter}",
            )

    if confidence_tier:
        try:
            tier = ConfidenceTier(confidence_tier.lower())
            filters.append(Document.confidence_tier == tier)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid confidence tier: {confidence_tier}",
            )

    if assigned_to:
        filters.append(Document.assigned_to == assigned_to)

    if created_by:
        filters.append(Document.created_by == created_by)

    if needs_review is not None:
        if needs_review:
            filters.append(Document.status == DocumentStatus.NEEDS_REVIEW)
        else:
            filters.append(Document.status != DocumentStatus.NEEDS_REVIEW)

    if search:
        filters.append(
            or_(
                Document.filename.ilike(f"%{search}%"),
                Document.original_filename.ilike(f"%{search}%"),
            )
        )

    if filters:
        query = query.where(and_(*filters))

    # Get total count
    count_query = select(func.count()).select_from(Document)
    if filters:
        count_query = count_query.where(and_(*filters))
    total_result = await session.execute(count_query)
    total = total_result.scalar() or 0

    # Apply pagination and ordering
    query = query.order_by(Document.created_at.desc()).offset(skip).limit(limit)

    result = await session.execute(query)
    documents = result.scalars().all()

    # Build response
    applications = []
    for doc in documents:
        applications.append(
            ApplicationSummary(
                id=doc.id,
                filename=doc.filename,
                original_filename=doc.original_filename,
                status=doc.status.value,
                confidence_tier=doc.confidence_tier.value if doc.confidence_tier else None,
                overall_confidence=doc.overall_confidence,
                created_at=doc.created_at,
                created_by=doc.created_by,
                assigned_to=doc.assigned_to,
                document_type=doc.document_type,
                page_count=doc.page_count,
                match_count=len(doc.matches),
                needs_review=doc.status == DocumentStatus.NEEDS_REVIEW,
            )
        )

    return ApplicationListResponse(
        applications=applications,
        total=total,
        skip=skip,
        limit=limit,
        has_more=(skip + limit) < total,
    )


@router.get("/queue", response_model=ApplicationListResponse)
async def get_validation_queue(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    confidence_tier: Optional[str] = Query(None, description="Filter by tier: medium, low"),
    session: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
) -> ApplicationListResponse:
    """
    Get the validation queue - applications needing human review.

    Returns documents with status=needs_review, ordered by priority.
    Medium confidence applications are prioritized.
    """
    query = select(Document).options(
        selectinload(Document.matches)
    ).where(Document.status == DocumentStatus.NEEDS_REVIEW)

    if confidence_tier:
        try:
            tier = ConfidenceTier(confidence_tier.lower())
            query = query.where(Document.confidence_tier == tier)
        except ValueError:
            pass

    # Order by: medium tier first, then by creation date
    query = query.order_by(
        # Medium tier gets priority (most actionable)
        (Document.confidence_tier == ConfidenceTier.MEDIUM).desc(),
        Document.created_at.asc(),
    ).offset(skip).limit(limit)

    # Count
    count_query = select(func.count()).select_from(Document).where(
        Document.status == DocumentStatus.NEEDS_REVIEW
    )
    if confidence_tier:
        try:
            tier = ConfidenceTier(confidence_tier.lower())
            count_query = count_query.where(Document.confidence_tier == tier)
        except ValueError:
            pass

    total_result = await session.execute(count_query)
    total = total_result.scalar() or 0

    result = await session.execute(query)
    documents = result.scalars().all()

    applications = [
        ApplicationSummary(
            id=doc.id,
            filename=doc.filename,
            original_filename=doc.original_filename,
            status=doc.status.value,
            confidence_tier=doc.confidence_tier.value if doc.confidence_tier else None,
            overall_confidence=doc.overall_confidence,
            created_at=doc.created_at,
            created_by=doc.created_by,
            assigned_to=doc.assigned_to,
            document_type=doc.document_type,
            page_count=doc.page_count,
            match_count=len(doc.matches),
            needs_review=True,
        )
        for doc in documents
    ]

    return ApplicationListResponse(
        applications=applications,
        total=total,
        skip=skip,
        limit=limit,
        has_more=(skip + limit) < total,
    )


@router.get("/stats")
async def get_application_stats(
    session: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
) -> dict:
    """
    Get application statistics for dashboard.

    Returns counts by status, confidence tier, and processing metrics.
    """
    # Total counts by status
    status_query = select(
        Document.status,
        func.count(Document.id).label("count"),
    ).group_by(Document.status)
    status_result = await session.execute(status_query)
    status_counts = {row[0].value: row[1] for row in status_result.fetchall()}

    # Counts by confidence tier
    tier_query = select(
        Document.confidence_tier,
        func.count(Document.id).label("count"),
    ).where(Document.confidence_tier.isnot(None)).group_by(Document.confidence_tier)
    tier_result = await session.execute(tier_query)
    tier_counts = {row[0].value if row[0] else "unknown": row[1] for row in tier_result.fetchall()}

    # Validation queue count
    queue_count_query = select(func.count()).select_from(Document).where(
        Document.status == DocumentStatus.NEEDS_REVIEW
    )
    queue_result = await session.execute(queue_count_query)
    queue_count = queue_result.scalar() or 0

    # Total documents
    total_query = select(func.count()).select_from(Document)
    total_result = await session.execute(total_query)
    total_documents = total_result.scalar() or 0

    # Approved count (automation rate numerator)
    approved_query = select(func.count()).select_from(Document).where(
        Document.status == DocumentStatus.APPROVED
    )
    approved_result = await session.execute(approved_query)
    approved_count = approved_result.scalar() or 0

    # Calculate automation rate
    processed_count = status_counts.get("approved", 0) + status_counts.get("needs_review", 0)
    automation_rate = (
        (approved_count / processed_count * 100) if processed_count > 0 else 0.0
    )

    return {
        "total_documents": total_documents,
        "by_status": status_counts,
        "by_confidence_tier": tier_counts,
        "queue_count": queue_count,
        "automation_rate": round(automation_rate, 1),
        "processed_today": 0,  # TODO: Add date-based filtering
    }


@router.get("/{application_id}", response_model=ApplicationDetail)
async def get_application(
    application_id: UUID,
    session: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
) -> ApplicationDetail:
    """
    Get application details by ID.

    Returns full application data including extractions and matches.
    """
    query = select(Document).options(
        selectinload(Document.extractions),
        selectinload(Document.matches),
    ).where(Document.id == application_id)

    result = await session.execute(query)
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application {application_id} not found",
        )

    # Build extractions list
    extractions = [
        ExtractionSummary(
            id=ext.id,
            field_type=ext.field_type,
            field_value=ext.field_value,
            normalized_value=ext.normalized_value,
            page_number=ext.page_number,
            bounding_box=ext.bounding_box,
            ocr_confidence=ext.ocr_confidence,
        )
        for ext in doc.extractions
    ]

    # Build matches list
    matches = [
        MatchSummary(
            id=m.id,
            match_type=m.match_type,
            source_value=m.source_value,
            matched_value=m.matched_value,
            similarity_score=m.similarity_score,
            combined_confidence=m.combined_confidence,
            confidence_tier=m.confidence_tier.value,
            is_validated=m.is_validated,
            was_corrected=m.was_corrected,
            alternatives_count=len(m.alternatives.get("candidates", [])) if m.alternatives else 0,
        )
        for m in doc.matches
    ]

    return ApplicationDetail(
        id=doc.id,
        filename=doc.filename,
        original_filename=doc.original_filename,
        content_type=doc.content_type,
        file_size=doc.file_size,
        storage_bucket=doc.storage_bucket,
        storage_key=doc.storage_key,
        status=doc.status.value,
        confidence_tier=doc.confidence_tier.value if doc.confidence_tier else None,
        overall_confidence=doc.overall_confidence,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        created_by=doc.created_by,
        assigned_to=doc.assigned_to,
        document_type=doc.document_type,
        page_count=doc.page_count,
        language=doc.language,
        error_message=doc.error_message,
        error_code=doc.error_code,
        extractions=extractions,
        matches=matches,
    )


@router.patch("/{application_id}")
async def update_application(
    application_id: UUID,
    update: ApplicationUpdate,
    session: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
) -> dict:
    """
    Update application details.

    Used for assigning to users and updating metadata.
    """
    query = select(Document).where(Document.id == application_id)
    result = await session.execute(query)
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application {application_id} not found",
        )

    # Update fields
    if update.assigned_to is not None:
        doc.assigned_to = update.assigned_to

    if update.document_type is not None:
        doc.document_type = update.document_type

    if update.status is not None:
        try:
            doc.status = DocumentStatus(update.status)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status: {update.status}",
            )

    await session.commit()

    return {
        "id": str(application_id),
        "message": "Application updated",
        "updated_fields": update.model_dump(exclude_none=True),
    }


@router.post("/{application_id}/validate", response_model=ValidationResponse)
async def validate_application(
    application_id: UUID,
    validation: ValidationRequest,
    session: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
) -> ValidationResponse:
    """
    Validate/approve an application.

    Records the validation decision and processes any corrections.
    For medium confidence applications requiring officer review.
    """
    query = select(Document).options(
        selectinload(Document.matches)
    ).where(Document.id == application_id)

    result = await session.execute(query)
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application {application_id} not found",
        )

    corrections_count = 0

    # Process corrections if any
    if validation.corrected_matches:
        for correction in validation.corrected_matches:
            match_id = correction.get("match_id")
            corrected_value = correction.get("corrected_value")
            corrected_ref_id = correction.get("corrected_reference_id")

            # Find the match
            for match in doc.matches:
                if str(match.id) == str(match_id):
                    match.was_corrected = True
                    if corrected_value:
                        match.corrected_value = corrected_value
                    if corrected_ref_id:
                        match.corrected_reference_id = UUID(corrected_ref_id)
                    match.is_validated = True
                    match.validated_by = current_user.get("sub", "unknown")
                    match.validated_at = datetime.utcnow()
                    corrections_count += 1
                    break

    # Update document status
    new_status = DocumentStatus.APPROVED if validation.approved else DocumentStatus.REJECTED
    doc.status = new_status

    # Create validation event for audit trail
    event = ValidationEvent(
        document_id=doc.id,
        user_id=current_user.get("sub", "unknown"),
        user_email=current_user.get("email"),
        user_roles=current_user.get("roles", []),
        action=ValidationAction.APPROVE if validation.approved else ValidationAction.REJECT,
        notes=validation.notes,
        metadata={
            "corrections_count": corrections_count,
            "previous_status": doc.status.value,
        },
    )
    session.add(event)

    await session.commit()

    return ValidationResponse(
        id=doc.id,
        validated=validation.approved,
        new_status=new_status.value,
        notes=validation.notes,
        corrections_count=corrections_count,
    )


@router.post("/{application_id}/assign")
async def assign_application(
    application_id: UUID,
    assignee: str = Query(..., description="User ID to assign to"),
    session: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
) -> dict:
    """
    Assign an application to a user for review.
    """
    query = select(Document).where(Document.id == application_id)
    result = await session.execute(query)
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application {application_id} not found",
        )

    doc.assigned_to = assignee
    await session.commit()

    return {
        "id": str(application_id),
        "assigned_to": assignee,
        "message": "Application assigned",
    }


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_application(
    application_id: UUID,
    session: AsyncSession = Depends(get_db),
    current_user = Depends(RequireRole(["administrator"])),
) -> None:
    """
    Delete an application and all associated data.

    Requires administrator role.
    """
    query = select(Document).where(Document.id == application_id)
    result = await session.execute(query)
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application {application_id} not found",
        )

    await session.delete(doc)
    await session.commit()
