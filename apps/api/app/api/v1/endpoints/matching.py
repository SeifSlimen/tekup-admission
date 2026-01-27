"""
Matching and similarity search endpoints.

Handles equivalence matching operations and similarity searches.
Integrates with the AI worker for semantic matching.
"""

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select, func, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.db.models import (
    Document,
    DocumentStatus,
    Match,
    ConfidenceTier,
    Extraction,
    ReferenceCourse,
    ReferenceCourseEmbedding,
    ProcessingJob,
    JobType,
    JobStatus,
)
from app.core.deps import get_current_user
from app.services.queue import QueueService
from app.core.config import settings


router = APIRouter()


# ===================
# Pydantic Schemas
# ===================


class MatchCandidate(BaseModel):
    """A match candidate with similarity score."""

    course_id: UUID
    title: str
    course_code: Optional[str] = None
    program: str
    similarity: float
    rank: int


class MatchDetail(BaseModel):
    """Detailed view of a match."""

    id: UUID
    document_id: UUID
    extraction_id: Optional[UUID] = None
    match_type: str
    source_value: str
    matched_value: Optional[str] = None
    matched_course_id: Optional[UUID] = None
    similarity_score: float
    combined_confidence: float
    confidence_tier: str
    score_ocr: Optional[float] = None
    score_semantic: Optional[float] = None
    score_history: Optional[float] = None
    is_validated: bool = False
    is_verified: bool = False
    was_corrected: bool = False
    alternatives: List[MatchCandidate] = []
    created_at: datetime

    class Config:
        from_attributes = True


class MatchingResultsResponse(BaseModel):
    """Response containing all matching results for a document."""

    document_id: UUID
    status: str
    overall_confidence: Optional[float] = None
    confidence_tier: Optional[str] = None
    matches: List[MatchDetail] = []
    summary: dict = {}


class MatchingRunResponse(BaseModel):
    """Response when starting a matching job."""

    document_id: UUID
    job_id: UUID
    status: str
    message: str


class SearchResult(BaseModel):
    """Result from a similarity search."""

    id: UUID
    title: str
    code: Optional[str] = None
    program: str
    similarity: float


class SearchResponse(BaseModel):
    """Response from a search endpoint."""

    query: str
    results: List[SearchResult]
    total: int


class MatchCorrectionRequest(BaseModel):
    """Request to correct a match."""

    match_id: UUID
    corrected_course_id: Optional[UUID] = None
    corrected_value: Optional[str] = None
    notes: Optional[str] = None


class MatchCorrectionResponse(BaseModel):
    """Response after correcting a match."""

    match_id: UUID
    corrected: bool
    correction_id: Optional[UUID] = None
    message: str


# ===================
# Endpoints
# ===================


@router.post("/{document_id}/run", response_model=MatchingRunResponse)
async def run_matching(
    document_id: UUID,
    force: bool = Query(False, description="Force re-run even if already processed"),
    session: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> MatchingRunResponse:
    """
    Run the matching pipeline for a document.

    1. Retrieves extracted data from OCR
    2. Generates embeddings
    3. Performs similarity search against reference curriculum
    4. Returns confidence-scored matches

    This queues a job for the AI worker to process.
    """
    # Check document exists
    query = select(Document).where(Document.id == document_id)
    result = await session.execute(query)
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found",
        )

    # Check if already has matches (unless force)
    if not force:
        matches_query = select(func.count()).select_from(Match).where(Match.document_id == document_id)
        matches_result = await session.execute(matches_query)
        match_count = matches_result.scalar() or 0
        if match_count > 0:
            return MatchingRunResponse(
                document_id=document_id,
                job_id=UUID("00000000-0000-0000-0000-000000000000"),
                status="already_processed",
                message=f"Document already has {match_count} matches. Use force=true to re-run.",
            )

    # Create a processing job
    job = ProcessingJob(
        document_id=document_id,
        job_type=JobType.MATCHING,
        status=JobStatus.PENDING,
    )
    session.add(job)
    await session.flush()

    # Queue the job
    try:
        queue_service = QueueService()
        await queue_service.enqueue_job(
            job_type="matching",
            document_id=str(document_id),
            job_id=str(job.id),
        )
    except Exception as e:
        job.status = JobStatus.FAILED
        job.error_message = str(e)
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to queue matching job: {str(e)}",
        )

    # Update document status
    doc.status = DocumentStatus.PROCESSING
    await session.commit()

    return MatchingRunResponse(
        document_id=document_id,
        job_id=job.id,
        status="queued",
        message="Matching pipeline started",
    )


@router.get("/{document_id}/results", response_model=MatchingResultsResponse)
async def get_matching_results(
    document_id: UUID,
    session: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> MatchingResultsResponse:
    """
    Get matching results for a document.

    Returns all matches with confidence scores organized by tier.
    """
    # Get document
    query = select(Document).where(Document.id == document_id)
    result = await session.execute(query)
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found",
        )

    # Get matches
    matches_query = select(Match).where(Match.document_id == document_id).order_by(Match.created_at)
    matches_result = await session.execute(matches_query)
    matches = matches_result.scalars().all()

    # Build match details
    match_details = []
    tier_counts = {"high": 0, "medium": 0, "low": 0}

    for m in matches:
        # Parse alternatives from JSONB
        alternatives = []
        if m.alternatives and isinstance(m.alternatives, dict):
            for i, alt in enumerate(m.alternatives.get("candidates", [])[:5]):
                alternatives.append(
                    MatchCandidate(
                        course_id=UUID(alt["course_id"]) if "course_id" in alt else UUID("00000000-0000-0000-0000-000000000000"),
                        title=alt.get("title", "Unknown"),
                        course_code=alt.get("course_code"),
                        program=alt.get("program", "Unknown"),
                        similarity=alt.get("similarity", 0.0),
                        rank=i + 2,  # Best match is rank 1, alternatives start at 2
                    )
                )

        match_details.append(
            MatchDetail(
                id=m.id,
                document_id=m.document_id,
                extraction_id=m.extraction_id,
                match_type=m.match_type,
                source_value=m.source_value,
                matched_value=m.matched_value,
                matched_course_id=m.matched_course_id,
                similarity_score=m.similarity_score,
                combined_confidence=m.combined_confidence,
                confidence_tier=m.confidence_tier.value,
                score_ocr=m.score_ocr,
                score_semantic=m.score_semantic,
                score_history=m.score_history,
                is_validated=m.is_validated,
                is_verified=m.is_verified,
                was_corrected=m.was_corrected,
                alternatives=alternatives,
                created_at=m.created_at,
            )
        )

        # Count tiers
        tier_counts[m.confidence_tier.value] += 1

    # Calculate summary
    total_matches = len(matches)
    avg_confidence = (
        sum(m.combined_confidence for m in matches) / total_matches
        if total_matches > 0
        else 0.0
    )

    return MatchingResultsResponse(
        document_id=document_id,
        status=doc.status.value,
        overall_confidence=doc.overall_confidence,
        confidence_tier=doc.confidence_tier.value if doc.confidence_tier else None,
        matches=match_details,
        summary={
            "total_matches": total_matches,
            "avg_confidence": round(avg_confidence, 2),
            "by_tier": tier_counts,
            "needs_review": tier_counts["medium"] + tier_counts["low"] > 0,
        },
    )


@router.get("/{document_id}/match/{match_id}", response_model=MatchDetail)
async def get_match_detail(
    document_id: UUID,
    match_id: UUID,
    session: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> MatchDetail:
    """
    Get detailed information about a specific match.

    Includes alternatives and all scoring components.
    """
    query = select(Match).where(
        Match.id == match_id,
        Match.document_id == document_id,
    )
    result = await session.execute(query)
    m = result.scalar_one_or_none()

    if not m:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match {match_id} not found",
        )

    # Parse alternatives
    alternatives = []
    if m.alternatives and isinstance(m.alternatives, dict):
        for i, alt in enumerate(m.alternatives.get("candidates", [])[:5]):
            alternatives.append(
                MatchCandidate(
                    course_id=UUID(alt["course_id"]) if "course_id" in alt else UUID("00000000-0000-0000-0000-000000000000"),
                    title=alt.get("title", "Unknown"),
                    course_code=alt.get("course_code"),
                    program=alt.get("program", "Unknown"),
                    similarity=alt.get("similarity", 0.0),
                    rank=i + 2,
                )
            )

    return MatchDetail(
        id=m.id,
        document_id=m.document_id,
        extraction_id=m.extraction_id,
        match_type=m.match_type,
        source_value=m.source_value,
        matched_value=m.matched_value,
        matched_course_id=m.matched_course_id,
        similarity_score=m.similarity_score,
        combined_confidence=m.combined_confidence,
        confidence_tier=m.confidence_tier.value,
        score_ocr=m.score_ocr,
        score_semantic=m.score_semantic,
        score_history=m.score_history,
        is_validated=m.is_validated,
        is_verified=m.is_verified,
        was_corrected=m.was_corrected,
        alternatives=alternatives,
        created_at=m.created_at,
    )


@router.post("/{document_id}/match/{match_id}/select-alternative")
async def select_alternative(
    document_id: UUID,
    match_id: UUID,
    course_id: UUID = Query(..., description="Course ID to select as the match"),
    session: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Select an alternative match for a subject.

    Used when the user picks a different course from the top-k alternatives.
    """
    # Get the match
    query = select(Match).where(
        Match.id == match_id,
        Match.document_id == document_id,
    )
    result = await session.execute(query)
    m = result.scalar_one_or_none()

    if not m:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match {match_id} not found",
        )

    # Verify the course exists
    course_query = select(ReferenceCourse).where(ReferenceCourse.id == course_id)
    course_result = await session.execute(course_query)
    course = course_result.scalar_one_or_none()

    if not course:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Course {course_id} not found",
        )

    # Update the match
    m.manual_override_course_id = course_id
    m.matched_course_id = course_id
    m.matched_value = course.title
    m.was_corrected = True
    m.is_validated = True
    m.validated_by = current_user.get("sub", "unknown")
    m.validated_at = datetime.utcnow()

    await session.commit()

    return {
        "match_id": str(match_id),
        "selected_course_id": str(course_id),
        "selected_course_title": course.title,
        "message": "Alternative selected successfully",
    }


@router.post("/search/courses", response_model=SearchResponse)
async def search_courses(
    query: str = Query(..., min_length=2, description="Search query"),
    program: Optional[str] = Query(None, description="Filter by program"),
    limit: int = Query(10, ge=1, le=50),
    session: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> SearchResponse:
    """
    Search for courses using semantic similarity.

    Uses vector similarity search on course embeddings.
    Falls back to text search if embeddings are not available.
    """
    # Try to get embedding for the query (would need embedding service)
    # For now, fall back to text search
    search_query = select(ReferenceCourse).where(
        ReferenceCourse.is_active == True,
        ReferenceCourse.title.ilike(f"%{query}%"),
    )

    if program:
        search_query = search_query.where(ReferenceCourse.program == program)

    search_query = search_query.limit(limit)

    result = await session.execute(search_query)
    courses = result.scalars().all()

    results = [
        SearchResult(
            id=c.id,
            title=c.title,
            code=c.course_code,
            program=c.program,
            similarity=0.8,  # Text search doesn't give real similarity
        )
        for c in courses
    ]

    return SearchResponse(
        query=query,
        results=results,
        total=len(results),
    )


@router.post("/search/semantic", response_model=SearchResponse)
async def search_semantic(
    query: str = Query(..., min_length=2, description="Search query"),
    program: Optional[str] = Query(None, description="Filter by program"),
    limit: int = Query(10, ge=1, le=50),
    session: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> SearchResponse:
    """
    Search for courses using semantic similarity with embeddings.

    Requires the query to be embedded and compared against stored embeddings.
    """
    # This would normally call the embedding service
    # For now, return a placeholder indicating the semantic search capability
    return SearchResponse(
        query=query,
        results=[],
        total=0,
    )


@router.post("/corrections", response_model=MatchCorrectionResponse)
async def submit_match_correction(
    correction: MatchCorrectionRequest,
    session: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> MatchCorrectionResponse:
    """
    Submit a human correction for a match.

    Stores corrections in the corrections table for improving future matching accuracy.
    This feeds into the Correction Memory system (Section 6.5).
    """
    from app.services.correction import CorrectionMemoryService

    # Get the match
    query = select(Match).where(Match.id == correction.match_id)
    result = await session.execute(query)
    m = result.scalar_one_or_none()

    if not m:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match {correction.match_id} not found",
        )

    # Update the match
    m.was_corrected = True
    if correction.corrected_course_id:
        m.corrected_reference_id = correction.corrected_course_id
        m.manual_override_course_id = correction.corrected_course_id
    if correction.corrected_value:
        m.corrected_value = correction.corrected_value
    m.is_validated = True
    m.validated_by = current_user.get("sub", "unknown")
    m.validated_at = datetime.utcnow()
    if correction.notes:
        m.validation_notes = correction.notes

    # Create correction in correction memory
    correction_service = CorrectionMemoryService(session)

    # Generate embedding placeholder (would need actual embedding service)
    embedding_placeholder = [0.0] * 384

    correction_id = await correction_service.create_correction(
        original_text=m.source_value,
        original_embedding=embedding_placeholder,
        corrected_text=correction.corrected_value,
        corrected_course_id=correction.corrected_course_id,
        correction_type="course" if correction.corrected_course_id else "text",
        field_type=m.match_type,
        program=None,
        created_by=current_user.get("sub", "unknown"),
        match_id=m.id,
        document_id=m.document_id,
    )

    await session.commit()

    return MatchCorrectionResponse(
        match_id=m.id,
        corrected=True,
        correction_id=correction_id,
        message="Correction recorded and added to learning memory",
    )


@router.get("/stats")
async def get_matching_stats(
    session: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Get matching statistics across all documents.

    Returns accuracy metrics, tier distribution, and correction rates.
    """
    # Total matches
    total_query = select(func.count()).select_from(Match)
    total_result = await session.execute(total_query)
    total_matches = total_result.scalar() or 0

    # By tier
    tier_query = select(
        Match.confidence_tier,
        func.count(Match.id).label("count"),
    ).group_by(Match.confidence_tier)
    tier_result = await session.execute(tier_query)
    tier_counts = {row[0].value: row[1] for row in tier_result.fetchall()}

    # Validated count
    validated_query = select(func.count()).select_from(Match).where(Match.is_validated == True)
    validated_result = await session.execute(validated_query)
    validated_count = validated_result.scalar() or 0

    # Corrected count
    corrected_query = select(func.count()).select_from(Match).where(Match.was_corrected == True)
    corrected_result = await session.execute(corrected_query)
    corrected_count = corrected_result.scalar() or 0

    # Average confidence
    avg_query = select(func.avg(Match.combined_confidence))
    avg_result = await session.execute(avg_query)
    avg_confidence = avg_result.scalar() or 0.0

    return {
        "total_matches": total_matches,
        "by_tier": tier_counts,
        "validated_count": validated_count,
        "corrected_count": corrected_count,
        "correction_rate": round(corrected_count / total_matches * 100, 1) if total_matches > 0 else 0.0,
        "avg_confidence": round(float(avg_confidence), 2),
        "accuracy_rate": round((total_matches - corrected_count) / total_matches * 100, 1) if total_matches > 0 else 100.0,
    }
