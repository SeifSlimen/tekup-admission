"""Curriculum management endpoints.

Handles reference curriculum CRUD and CSV upload.
"""

import csv
import io
import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, get_db
from app.models.user import User

logger = logging.getLogger(__name__)
router = APIRouter()


# ============== Schemas ==============

class CourseCreate(BaseModel):
    """Schema for creating a course."""

    program: str = Field(..., max_length=100)
    department: str | None = Field(None, max_length=100)
    course_code: str | None = Field(None, max_length=50)
    title: str = Field(..., max_length=500)
    title_en: str | None = Field(None, max_length=500)
    title_fr: str | None = Field(None, max_length=500)
    description: str | None = None
    credits: float | None = None
    language: str = Field("en", pattern="^(en|fr)$")
    academic_year: str | None = Field(None, max_length=20)
    semester: int | None = Field(None, ge=1, le=6)


class CourseUpdate(BaseModel):
    """Schema for updating a course."""

    program: str | None = Field(None, max_length=100)
    department: str | None = Field(None, max_length=100)
    course_code: str | None = Field(None, max_length=50)
    title: str | None = Field(None, max_length=500)
    title_en: str | None = Field(None, max_length=500)
    title_fr: str | None = Field(None, max_length=500)
    description: str | None = None
    credits: float | None = None
    language: str | None = Field(None, pattern="^(en|fr)$")
    academic_year: str | None = Field(None, max_length=20)
    semester: int | None = Field(None, ge=1, le=6)
    is_active: bool | None = None


class CourseResponse(BaseModel):
    """Schema for course response."""

    id: UUID
    program: str
    department: str | None
    course_code: str | None
    title: str
    title_en: str | None
    title_fr: str | None
    description: str | None
    credits: float | None
    language: str
    academic_year: str | None
    semester: int | None
    is_active: bool
    has_embedding: bool = False

    model_config = {"from_attributes": True}


class CourseListResponse(BaseModel):
    """Paginated course list response."""

    items: list[CourseResponse]
    total: int
    page: int
    page_size: int
    pages: int


class CSVUploadResponse(BaseModel):
    """Response for CSV upload."""

    imported: int
    skipped: int
    errors: list[str]


class EmbeddingTriggerResponse(BaseModel):
    """Response for embedding generation trigger."""

    message: str
    courses_queued: int


# ============== Endpoints ==============

@router.get("", response_model=CourseListResponse)
async def list_courses(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    program: str | None = Query(None),
    search: str | None = Query(None),
    active_only: bool = Query(True),
) -> CourseListResponse:
    """List reference courses with pagination and filtering."""
    # Build query
    base_query = """
        SELECT
            rc.id, rc.program, rc.department, rc.course_code, rc.title,
            rc.title_en, rc.title_fr, rc.description, rc.credits,
            rc.language, rc.academic_year, rc.semester, rc.is_active,
            EXISTS(SELECT 1 FROM app.reference_course_embeddings rce WHERE rce.course_id = rc.id) as has_embedding
        FROM app.reference_courses rc
        WHERE 1=1
    """

    count_query = "SELECT COUNT(*) FROM app.reference_courses rc WHERE 1=1"
    params = {}

    if active_only:
        base_query += " AND rc.is_active = true"
        count_query += " AND rc.is_active = true"

    if program:
        base_query += " AND rc.program = :program"
        count_query += " AND rc.program = :program"
        params["program"] = program

    if search:
        base_query += " AND (rc.title ILIKE :search OR rc.course_code ILIKE :search)"
        count_query += " AND (rc.title ILIKE :search OR rc.course_code ILIKE :search)"
        params["search"] = f"%{search}%"

    # Get total count
    result = await db.execute(text(count_query), params)
    total = result.scalar() or 0

    # Add pagination
    offset = (page - 1) * page_size
    base_query += f" ORDER BY rc.program, rc.title LIMIT {page_size} OFFSET {offset}"

    # Execute query
    result = await db.execute(text(base_query), params)
    rows = result.fetchall()

    items = [
        CourseResponse(
            id=row[0],
            program=row[1],
            department=row[2],
            course_code=row[3],
            title=row[4],
            title_en=row[5],
            title_fr=row[6],
            description=row[7],
            credits=row[8],
            language=row[9],
            academic_year=row[10],
            semester=row[11],
            is_active=row[12],
            has_embedding=row[13],
        )
        for row in rows
    ]

    return CourseListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )


@router.post("", response_model=CourseResponse, status_code=status.HTTP_201_CREATED)
async def create_course(
    course: CourseCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> CourseResponse:
    """Create a new reference course."""
    query = text("""
        INSERT INTO app.reference_courses
            (program, department, course_code, title, title_en, title_fr,
             description, credits, language, academic_year, semester, created_at, updated_at)
        VALUES
            (:program, :department, :course_code, :title, :title_en, :title_fr,
             :description, :credits, :language, :academic_year, :semester, now(), now())
        RETURNING id, program, department, course_code, title, title_en, title_fr,
                  description, credits, language, academic_year, semester, is_active
    """)

    result = await db.execute(query, course.model_dump())
    row = result.fetchone()
    await db.commit()

    return CourseResponse(
        id=row[0],
        program=row[1],
        department=row[2],
        course_code=row[3],
        title=row[4],
        title_en=row[5],
        title_fr=row[6],
        description=row[7],
        credits=row[8],
        language=row[9],
        academic_year=row[10],
        semester=row[11],
        is_active=row[12],
        has_embedding=False,
    )


@router.get("/{course_id}", response_model=CourseResponse)
async def get_course(
    course_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> CourseResponse:
    """Get a specific course by ID."""
    query = text("""
        SELECT
            rc.id, rc.program, rc.department, rc.course_code, rc.title,
            rc.title_en, rc.title_fr, rc.description, rc.credits,
            rc.language, rc.academic_year, rc.semester, rc.is_active,
            EXISTS(SELECT 1 FROM app.reference_course_embeddings rce WHERE rce.course_id = rc.id) as has_embedding
        FROM app.reference_courses rc
        WHERE rc.id = :course_id
    """)

    result = await db.execute(query, {"course_id": course_id})
    row = result.fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Course not found")

    return CourseResponse(
        id=row[0],
        program=row[1],
        department=row[2],
        course_code=row[3],
        title=row[4],
        title_en=row[5],
        title_fr=row[6],
        description=row[7],
        credits=row[8],
        language=row[9],
        academic_year=row[10],
        semester=row[11],
        is_active=row[12],
        has_embedding=row[13],
    )


@router.patch("/{course_id}", response_model=CourseResponse)
async def update_course(
    course_id: UUID,
    course_update: CourseUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> CourseResponse:
    """Update a course."""
    # Build dynamic update
    updates = course_update.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    set_clauses = ", ".join(f"{k} = :{k}" for k in updates.keys())
    set_clauses += ", updated_at = now()"

    query = text(f"""
        UPDATE app.reference_courses
        SET {set_clauses}
        WHERE id = :course_id
        RETURNING id, program, department, course_code, title, title_en, title_fr,
                  description, credits, language, academic_year, semester, is_active
    """)

    updates["course_id"] = course_id
    result = await db.execute(query, updates)
    row = result.fetchone()
    await db.commit()

    if not row:
        raise HTTPException(status_code=404, detail="Course not found")

    return CourseResponse(
        id=row[0],
        program=row[1],
        department=row[2],
        course_code=row[3],
        title=row[4],
        title_en=row[5],
        title_fr=row[6],
        description=row[7],
        credits=row[8],
        language=row[9],
        academic_year=row[10],
        semester=row[11],
        is_active=row[12],
        has_embedding=False,
    )


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_course(
    course_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> None:
    """Delete a course (soft delete by setting is_active=false)."""
    query = text("""
        UPDATE app.reference_courses
        SET is_active = false, updated_at = now()
        WHERE id = :course_id
    """)
    await db.execute(query, {"course_id": course_id})
    await db.commit()


@router.post("/upload-csv", response_model=CSVUploadResponse)
async def upload_curriculum_csv(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CSVUploadResponse:
    """Upload curriculum from CSV file.

    Expected columns: program, course_code, title, description, credits, language, academic_year, semester
    """
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="File must be a CSV")

    content = await file.read()
    try:
        decoded = content.decode("utf-8")
    except UnicodeDecodeError:
        decoded = content.decode("latin-1")

    reader = csv.DictReader(io.StringIO(decoded))

    imported = 0
    skipped = 0
    errors = []

    for i, row in enumerate(reader, start=2):
        try:
            # Required fields
            program = row.get("program", "").strip()
            title = row.get("title", "").strip()

            if not program or not title:
                errors.append(f"Row {i}: Missing required field (program or title)")
                skipped += 1
                continue

            # Optional fields
            course_code = row.get("course_code", "").strip() or None
            description = row.get("description", "").strip() or None
            credits = float(row["credits"]) if row.get("credits") else None
            language = row.get("language", "en").strip()
            academic_year = row.get("academic_year", "").strip() or None
            semester = int(row["semester"]) if row.get("semester") else None

            query = text("""
                INSERT INTO app.reference_courses
                    (program, course_code, title, description, credits, language, academic_year, semester, created_at, updated_at)
                VALUES
                    (:program, :course_code, :title, :description, :credits, :language, :academic_year, :semester, now(), now())
            """)

            await db.execute(
                query,
                {
                    "program": program,
                    "course_code": course_code,
                    "title": title,
                    "description": description,
                    "credits": credits,
                    "language": language,
                    "academic_year": academic_year,
                    "semester": semester,
                },
            )
            imported += 1

        except Exception as e:
            errors.append(f"Row {i}: {str(e)}")
            skipped += 1

    await db.commit()

    return CSVUploadResponse(
        imported=imported,
        skipped=skipped,
        errors=errors[:10],  # Limit error messages
    )


@router.post("/generate-embeddings", response_model=EmbeddingTriggerResponse)
async def trigger_embedding_generation(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    regenerate: bool = Query(False, description="Regenerate all embeddings"),
) -> EmbeddingTriggerResponse:
    """Trigger embedding generation for courses without embeddings.

    This queues a job for the AI worker to process.
    """
    # Count courses needing embeddings
    if regenerate:
        query = text("SELECT COUNT(*) FROM app.reference_courses WHERE is_active = true")
    else:
        query = text("""
            SELECT COUNT(*) FROM app.reference_courses rc
            WHERE rc.is_active = true
            AND NOT EXISTS (SELECT 1 FROM app.reference_course_embeddings rce WHERE rce.course_id = rc.id)
        """)

    result = await db.execute(query)
    count = result.scalar() or 0

    if count == 0:
        return EmbeddingTriggerResponse(
            message="All courses already have embeddings",
            courses_queued=0,
        )

    # Queue job for AI worker (via Redis)
    # For now, we'll do it inline in a separate endpoint
    # TODO: Queue via Redis for async processing

    return EmbeddingTriggerResponse(
        message=f"Queued {count} courses for embedding generation",
        courses_queued=count,
    )
