"""Correction Memory API endpoints.

Handles CRUD for corrections, thresholds, and metrics.
Implements Section 6.5 - Correction Memory administration.
"""

import logging
from datetime import date
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import (
    CurrentUser,
    DbSession,
    require_admin,
    require_officer,
    User,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# ============== Schemas ==============

class CorrectionCreate(BaseModel):
    """Schema for creating a correction."""

    original_text: str = Field(..., min_length=1)
    corrected_text: Optional[str] = None
    corrected_course_id: Optional[UUID] = None
    correction_type: str = Field(..., pattern="^(text|course|grade|reject)$")
    field_type: str = Field(..., pattern="^(subject|grade|institution|date)$")
    program: Optional[str] = Field(None, max_length=100)
    match_id: Optional[UUID] = None
    document_id: Optional[UUID] = None


class CorrectionResponse(BaseModel):
    """Schema for correction response."""

    id: UUID
    original_text: str
    corrected_text: Optional[str]
    corrected_course_id: Optional[UUID]
    corrected_course_title: Optional[str] = None
    correction_type: str
    field_type: str
    program: Optional[str]
    is_active: bool
    is_verified: bool
    usage_count: int
    success_rate: Optional[float]
    created_by: str
    created_at: str

    model_config = {"from_attributes": True}


class CorrectionListResponse(BaseModel):
    """Paginated correction list."""

    items: list[CorrectionResponse]
    total: int
    page: int
    page_size: int


class CorrectionStatsResponse(BaseModel):
    """Correction memory statistics."""

    total_corrections: int
    active_corrections: int
    verified_corrections: int
    total_usage: int
    avg_usage: float
    corrections_by_type: dict
    corrections_by_field: dict
    top_used_corrections: list[dict]


class ThresholdUpdate(BaseModel):
    """Schema for updating thresholds."""

    threshold_high: Optional[float] = Field(None, ge=0, le=100)
    threshold_medium: Optional[float] = Field(None, ge=0, le=100)
    correction_auto_apply: Optional[float] = Field(None, ge=0, le=100)
    correction_boost_min: Optional[float] = Field(None, ge=0, le=100)
    correction_boost_max: Optional[float] = Field(None, ge=0, le=100)
    correction_boost_value: Optional[float] = Field(None, ge=0, le=50)
    audit_sample_rate: Optional[float] = Field(None, ge=0, le=1)


class ThresholdResponse(BaseModel):
    """Threshold configuration response."""

    id: UUID
    program: Optional[str]
    field_type: Optional[str]
    threshold_high: float
    threshold_medium: float
    correction_auto_apply: float
    correction_boost_min: float
    correction_boost_max: float
    correction_boost_value: float
    audit_sample_rate: float
    modified_by: Optional[str]
    updated_at: str


class DailyMetricResponse(BaseModel):
    """Daily metrics response."""

    metric_date: str
    program: Optional[str]
    documents_processed: int
    matches_created: int
    corrections_applied: int
    tier_high_count: int
    tier_medium_count: int
    tier_low_count: int
    avg_confidence: Optional[float]
    validations_total: int
    validations_approved: int
    validations_corrected: int
    corrections_auto_applied: int
    corrections_boosted: int


class AuditSampleResponse(BaseModel):
    """Audit sample information."""

    match_id: UUID
    document_id: UUID
    source_value: str
    matched_value: Optional[str]
    confidence: float
    confidence_tier: str
    is_verified: bool
    created_at: str


# ============== Corrections Endpoints ==============

@router.get("", response_model=CorrectionListResponse)
async def list_corrections(
    db: DbSession,
    current_user: Annotated[User, Depends(require_officer)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    field_type: Optional[str] = Query(None),
    program: Optional[str] = Query(None),
    is_active: bool = Query(True),
    is_verified: Optional[bool] = Query(None),
) -> CorrectionListResponse:
    """List corrections with filtering."""
    # Build query
    base_query = """
        SELECT c.id, c.original_text, c.corrected_text, c.corrected_course_id,
               rc.title as corrected_course_title, c.correction_type, c.field_type,
               c.program, c.is_active, c.is_verified, c.usage_count, c.success_rate,
               c.created_by, c.created_at
        FROM app.corrections c
        LEFT JOIN app.reference_courses rc ON rc.id = c.corrected_course_id
        WHERE c.is_active = :is_active
    """
    count_query = "SELECT COUNT(*) FROM app.corrections c WHERE c.is_active = :is_active"
    params = {"is_active": is_active}

    if field_type:
        base_query += " AND c.field_type = :field_type"
        count_query += " AND c.field_type = :field_type"
        params["field_type"] = field_type

    if program:
        base_query += " AND c.program = :program"
        count_query += " AND c.program = :program"
        params["program"] = program

    if is_verified is not None:
        base_query += " AND c.is_verified = :is_verified"
        count_query += " AND c.is_verified = :is_verified"
        params["is_verified"] = is_verified

    # Get total count
    result = await db.execute(text(count_query), params)
    total = result.scalar() or 0

    # Add pagination
    offset = (page - 1) * page_size
    base_query += f" ORDER BY c.usage_count DESC, c.created_at DESC LIMIT {page_size} OFFSET {offset}"

    result = await db.execute(text(base_query), params)
    rows = result.fetchall()

    items = [
        CorrectionResponse(
            id=row[0],
            original_text=row[1],
            corrected_text=row[2],
            corrected_course_id=row[3],
            corrected_course_title=row[4],
            correction_type=row[5],
            field_type=row[6],
            program=row[7],
            is_active=row[8],
            is_verified=row[9],
            usage_count=row[10],
            success_rate=row[11],
            created_by=row[12],
            created_at=row[13].isoformat() if row[13] else "",
        )
        for row in rows
    ]

    return CorrectionListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=CorrectionResponse, status_code=status.HTTP_201_CREATED)
async def create_correction(
    correction: CorrectionCreate,
    db: DbSession,
    current_user: Annotated[User, Depends(require_officer)],
) -> CorrectionResponse:
    """Create a new correction (requires officer role)."""
    # Validate that either corrected_text or corrected_course_id is provided
    if correction.correction_type != "reject":
        if not correction.corrected_text and not correction.corrected_course_id:
            raise HTTPException(
                status_code=400,
                detail="Either corrected_text or corrected_course_id is required",
            )

    query = text("""
        INSERT INTO app.corrections
            (original_text, corrected_text, corrected_course_id, correction_type,
             field_type, program, match_id, document_id, created_by)
        VALUES
            (:original_text, :corrected_text, :corrected_course_id, :correction_type,
             :field_type, :program, :match_id, :document_id, :created_by)
        RETURNING id, is_active, is_verified, usage_count, success_rate, created_at
    """)

    result = await db.execute(
        query,
        {
            **correction.model_dump(),
            "created_by": current_user.sub,
        },
    )
    row = result.fetchone()
    await db.commit()

    # Get course title if needed
    course_title = None
    if correction.corrected_course_id:
        course_result = await db.execute(
            text("SELECT title FROM app.reference_courses WHERE id = :id"),
            {"id": correction.corrected_course_id},
        )
        course_row = course_result.fetchone()
        if course_row:
            course_title = course_row[0]

    return CorrectionResponse(
        id=row[0],
        original_text=correction.original_text,
        corrected_text=correction.corrected_text,
        corrected_course_id=correction.corrected_course_id,
        corrected_course_title=course_title,
        correction_type=correction.correction_type,
        field_type=correction.field_type,
        program=correction.program,
        is_active=row[1],
        is_verified=row[2],
        usage_count=row[3],
        success_rate=row[4],
        created_by=current_user.sub,
        created_at=row[5].isoformat(),
    )


@router.post("/{correction_id}/verify", response_model=CorrectionResponse)
async def verify_correction(
    correction_id: UUID,
    db: DbSession,
    current_user: Annotated[User, Depends(require_admin)],
) -> CorrectionResponse:
    """Verify a correction (admin only)."""
    query = text("""
        UPDATE app.corrections
        SET is_verified = true, verified_by = :verified_by, verified_at = now(), updated_at = now()
        WHERE id = :correction_id
        RETURNING id, original_text, corrected_text, corrected_course_id, correction_type,
                  field_type, program, is_active, is_verified, usage_count, success_rate,
                  created_by, created_at
    """)

    result = await db.execute(
        query,
        {"correction_id": correction_id, "verified_by": current_user.sub},
    )
    row = result.fetchone()
    await db.commit()

    if not row:
        raise HTTPException(status_code=404, detail="Correction not found")

    return CorrectionResponse(
        id=row[0],
        original_text=row[1],
        corrected_text=row[2],
        corrected_course_id=row[3],
        corrected_course_title=None,
        correction_type=row[4],
        field_type=row[5],
        program=row[6],
        is_active=row[7],
        is_verified=row[8],
        usage_count=row[9],
        success_rate=row[10],
        created_by=row[11],
        created_at=row[12].isoformat(),
    )


@router.delete("/{correction_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_correction(
    correction_id: UUID,
    db: DbSession,
    current_user: Annotated[User, Depends(require_admin)],
) -> None:
    """Deactivate a correction (soft delete, admin only)."""
    query = text("""
        UPDATE app.corrections
        SET is_active = false, updated_at = now()
        WHERE id = :correction_id
    """)
    await db.execute(query, {"correction_id": correction_id})
    await db.commit()


@router.get("/stats", response_model=CorrectionStatsResponse)
async def get_correction_stats(
    db: DbSession,
    current_user: Annotated[User, Depends(require_officer)],
    program: Optional[str] = Query(None),
) -> CorrectionStatsResponse:
    """Get correction memory statistics."""
    # Overall stats
    if program:
        stats_query = text("""
            SELECT
                COUNT(*) as total,
                COUNT(*) FILTER (WHERE is_active) as active,
                COUNT(*) FILTER (WHERE is_verified) as verified,
                COALESCE(SUM(usage_count), 0) as total_usage,
                COALESCE(AVG(usage_count), 0) as avg_usage
            FROM app.corrections
            WHERE program = :program
        """)
        result = await db.execute(stats_query, {"program": program})
    else:
        stats_query = text("""
            SELECT
                COUNT(*) as total,
                COUNT(*) FILTER (WHERE is_active) as active,
                COUNT(*) FILTER (WHERE is_verified) as verified,
                COALESCE(SUM(usage_count), 0) as total_usage,
                COALESCE(AVG(usage_count), 0) as avg_usage
            FROM app.corrections
        """)
        result = await db.execute(stats_query)

    row = result.fetchone()

    # By type
    type_query = text("""
        SELECT correction_type, COUNT(*)
        FROM app.corrections WHERE is_active = true
        GROUP BY correction_type
    """)
    type_result = await db.execute(type_query)
    by_type = {r[0]: r[1] for r in type_result.fetchall()}

    # By field
    field_query = text("""
        SELECT field_type, COUNT(*)
        FROM app.corrections WHERE is_active = true
        GROUP BY field_type
    """)
    field_result = await db.execute(field_query)
    by_field = {r[0]: r[1] for r in field_result.fetchall()}

    # Top used
    top_query = text("""
        SELECT id, original_text, usage_count
        FROM app.corrections
        WHERE is_active = true AND usage_count > 0
        ORDER BY usage_count DESC
        LIMIT 10
    """)
    top_result = await db.execute(top_query)
    top_used = [
        {"id": str(r[0]), "original_text": r[1][:100], "usage_count": r[2]}
        for r in top_result.fetchall()
    ]

    return CorrectionStatsResponse(
        total_corrections=row[0] or 0,
        active_corrections=row[1] or 0,
        verified_corrections=row[2] or 0,
        total_usage=row[3] or 0,
        avg_usage=round(row[4] or 0, 2),
        corrections_by_type=by_type,
        corrections_by_field=by_field,
        top_used_corrections=top_used,
    )


# ============== Thresholds Endpoints ==============

@router.get("/thresholds", response_model=list[ThresholdResponse])
async def list_thresholds(
    db: DbSession,
    current_user: Annotated[User, Depends(require_admin)],
) -> list[ThresholdResponse]:
    """List all threshold configurations."""
    query = text("""
        SELECT id, program, field_type, threshold_high, threshold_medium,
               correction_auto_apply, correction_boost_min, correction_boost_max,
               correction_boost_value, audit_sample_rate, modified_by, updated_at
        FROM app.admin_thresholds
        ORDER BY program NULLS LAST, field_type NULLS LAST
    """)
    result = await db.execute(query)
    rows = result.fetchall()

    return [
        ThresholdResponse(
            id=row[0],
            program=row[1],
            field_type=row[2],
            threshold_high=row[3],
            threshold_medium=row[4],
            correction_auto_apply=row[5],
            correction_boost_min=row[6],
            correction_boost_max=row[7],
            correction_boost_value=row[8],
            audit_sample_rate=row[9],
            modified_by=row[10],
            updated_at=row[11].isoformat() if row[11] else "",
        )
        for row in rows
    ]


@router.patch("/thresholds/{threshold_id}", response_model=ThresholdResponse)
async def update_threshold(
    threshold_id: UUID,
    update: ThresholdUpdate,
    db: DbSession,
    current_user: Annotated[User, Depends(require_admin)],
) -> ThresholdResponse:
    """Update threshold configuration (admin only)."""
    updates = update.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    set_clauses = ", ".join(f"{k} = :{k}" for k in updates.keys())
    set_clauses += ", modified_by = :modified_by, updated_at = now()"

    query = text(f"""
        UPDATE app.admin_thresholds
        SET {set_clauses}
        WHERE id = :threshold_id
        RETURNING id, program, field_type, threshold_high, threshold_medium,
                  correction_auto_apply, correction_boost_min, correction_boost_max,
                  correction_boost_value, audit_sample_rate, modified_by, updated_at
    """)

    updates["threshold_id"] = threshold_id
    updates["modified_by"] = current_user.sub

    result = await db.execute(query, updates)
    row = result.fetchone()
    await db.commit()

    if not row:
        raise HTTPException(status_code=404, detail="Threshold not found")

    return ThresholdResponse(
        id=row[0],
        program=row[1],
        field_type=row[2],
        threshold_high=row[3],
        threshold_medium=row[4],
        correction_auto_apply=row[5],
        correction_boost_min=row[6],
        correction_boost_max=row[7],
        correction_boost_value=row[8],
        audit_sample_rate=row[9],
        modified_by=row[10],
        updated_at=row[11].isoformat(),
    )


# ============== Metrics Endpoints ==============

@router.get("/metrics/daily", response_model=list[DailyMetricResponse])
async def get_daily_metrics(
    db: DbSession,
    current_user: Annotated[User, Depends(require_officer)],
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    program: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=365),
) -> list[DailyMetricResponse]:
    """Get daily metrics for monitoring."""
    query = """
        SELECT metric_date, program, documents_processed, matches_created,
               corrections_applied, tier_high_count, tier_medium_count, tier_low_count,
               avg_confidence, validations_total, validations_approved, validations_corrected,
               corrections_auto_applied, corrections_boosted
        FROM app.daily_metrics
        WHERE 1=1
    """
    params = {}

    if start_date:
        query += " AND metric_date >= :start_date"
        params["start_date"] = start_date

    if end_date:
        query += " AND metric_date <= :end_date"
        params["end_date"] = end_date

    if program:
        query += " AND program = :program"
        params["program"] = program

    query += f" ORDER BY metric_date DESC LIMIT {limit}"

    result = await db.execute(text(query), params)
    rows = result.fetchall()

    return [
        DailyMetricResponse(
            metric_date=row[0].isoformat(),
            program=row[1],
            documents_processed=row[2],
            matches_created=row[3],
            corrections_applied=row[4],
            tier_high_count=row[5],
            tier_medium_count=row[6],
            tier_low_count=row[7],
            avg_confidence=row[8],
            validations_total=row[9],
            validations_approved=row[10],
            validations_corrected=row[11],
            corrections_auto_applied=row[12],
            corrections_boosted=row[13],
        )
        for row in rows
    ]


# ============== Audit Sampling Endpoints ==============

@router.get("/audit-sample", response_model=list[AuditSampleResponse])
async def get_audit_sample(
    db: DbSession,
    current_user: Annotated[User, Depends(require_admin)],
    limit: int = Query(20, ge=1, le=100),
    verified: Optional[bool] = Query(None),
) -> list[AuditSampleResponse]:
    """Get matches selected for audit sampling (HIGH tier 5% sample)."""
    query = """
        SELECT m.id, m.document_id, m.source_value, m.matched_value,
               m.combined_confidence, m.confidence_tier, m.is_verified, m.created_at
        FROM app.matches m
        WHERE m.audit_selected = true
    """
    params = {}

    if verified is not None:
        query += " AND m.is_verified = :verified"
        params["verified"] = verified

    query += f" ORDER BY m.created_at DESC LIMIT {limit}"

    result = await db.execute(text(query), params)
    rows = result.fetchall()

    return [
        AuditSampleResponse(
            match_id=row[0],
            document_id=row[1],
            source_value=row[2],
            matched_value=row[3],
            confidence=row[4],
            confidence_tier=row[5].value if hasattr(row[5], "value") else row[5],
            is_verified=row[6],
            created_at=row[7].isoformat(),
        )
        for row in rows
    ]
