"""
SQLAlchemy models for the TEKUP Admission System.

Implements the data model per Section 8.4 and Phase 2 specifications.
"""

import enum
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB, ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector

from app.db.base import Base


# ===================
# Enums
# ===================

class DocumentStatus(str, enum.Enum):
    """Document processing status."""

    UPLOADED = "uploaded"
    QUEUED = "queued"
    PROCESSING = "processing"
    NEEDS_REVIEW = "needs_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    FAILED = "failed"
    UNPROCESSABLE = "unprocessable"


class JobStatus(str, enum.Enum):
    """Processing job status."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobType(str, enum.Enum):
    """Types of processing jobs."""

    OCR = "ocr"
    EMBEDDING = "embedding"
    MATCHING = "matching"
    FULL_PIPELINE = "full_pipeline"


class ConfidenceTier(str, enum.Enum):
    """Confidence tier classification (Section 6.4)."""

    HIGH = "high"      # >= 85%
    MEDIUM = "medium"  # 60-84%
    LOW = "low"        # < 60%


class ValidationAction(str, enum.Enum):
    """Types of validation actions."""

    APPROVE = "approve"
    REJECT = "reject"
    CORRECT = "correct"
    ESCALATE = "escalate"
    COMMENT = "comment"


# ===================
# Models
# ===================

class Document(Base):
    """
    Represents an uploaded document (transcript, diploma, etc.).

    Tracks the full lifecycle from upload through processing and validation.
    """

    __tablename__ = "documents"

    # File information
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)

    # Storage location
    storage_bucket: Mapped[str] = mapped_column(String(100), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)

    # Processing status
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus),
        default=DocumentStatus.UPLOADED,
        nullable=False,
        index=True,
    )

    # Ownership and tracking
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    assigned_to: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Processing metadata
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    language: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    document_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Overall confidence after matching
    overall_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    confidence_tier: Mapped[Optional[ConfidenceTier]] = mapped_column(
        Enum(ConfidenceTier),
        nullable=True,
        index=True,
    )

    # Error tracking
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Relationships
    pages: Mapped[List["DocumentPage"]] = relationship(
        "DocumentPage",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    extractions: Mapped[List["Extraction"]] = relationship(
        "Extraction",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    matches: Mapped[List["Match"]] = relationship(
        "Match",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    jobs: Mapped[List["ProcessingJob"]] = relationship(
        "ProcessingJob",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    validation_events: Mapped[List["ValidationEvent"]] = relationship(
        "ValidationEvent",
        back_populates="document",
        cascade="all, delete-orphan",
    )


class DocumentPage(Base):
    """
    Represents a single page of a multi-page document.

    Stores page-level images and OCR results.
    """

    __tablename__ = "document_pages"

    document_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)

    # Page image storage
    image_bucket: Mapped[str] = mapped_column(String(100), nullable=False)
    image_key: Mapped[str] = mapped_column(String(500), nullable=False)

    # OCR results for this page
    ocr_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ocr_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ocr_layout: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    # Relationship
    document: Mapped["Document"] = relationship("Document", back_populates="pages")

    __table_args__ = (
        Index("ix_document_pages_doc_page", "document_id", "page_number"),
        {"schema": "app"},
    )


class Extraction(Base):
    """
    Represents extracted data from OCR processing.

    Stores structured data extracted from documents (subjects, grades, etc.).
    """

    __tablename__ = "extractions"

    document_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # What was extracted
    field_type: Mapped[str] = mapped_column(String(50), nullable=False)
    field_value: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Location in document
    page_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    bounding_box: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    # Confidence
    ocr_confidence: Mapped[float] = mapped_column(Float, nullable=False)

    # For grade extractions
    subject_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    grade_value: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    credits: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Embedding for similarity matching (384 dimensions for MiniLM)
    embedding: Mapped[Optional[list]] = mapped_column(Vector(384), nullable=True)

    # Relationship
    document: Mapped["Document"] = relationship("Document", back_populates="extractions")


class Match(Base):
    """
    Represents a match between extracted data and reference data.

    Links extractions to reference entities with similarity scores.
    Supports Phase 4 semantic matching with reference courses.
    """

    __tablename__ = "matches"

    document_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    extraction_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.extractions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # What was matched
    match_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_value: Mapped[str] = mapped_column(Text, nullable=False)

    # Match result
    matched_reference_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        nullable=True,
    )
    matched_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Phase 4: Semantic matching to reference courses
    matched_course_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.reference_courses.id", ondelete="SET NULL"),
        nullable=True,
    )
    manual_override_course_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.reference_courses.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Scoring
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    combined_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_tier: Mapped[ConfidenceTier] = mapped_column(
        Enum(ConfidenceTier),
        nullable=False,
        index=True,
    )

    # Phase 4: Explainable confidence components (Section 6.4)
    score_ocr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    score_semantic: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    score_history: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Alternative matches (top-k)
    alternatives: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    # Human validation
    is_validated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    validated_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    validated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    validation_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Phase 4: Verification tracking (separate from validation)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    verified_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Correction tracking
    was_corrected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    corrected_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    corrected_reference_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        nullable=True,
    )

    # Phase 5: Correction Memory integration
    audit_selected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    correction_applied_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.corrections.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationship
    document: Mapped["Document"] = relationship("Document", back_populates="matches")


class ProcessingJob(Base):
    """
    Represents a background processing job.

    Tracks job lifecycle for async processing via Redis queue.
    """

    __tablename__ = "processing_jobs"

    document_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Job type and status
    job_type: Mapped[JobType] = mapped_column(Enum(JobType), nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus),
        default=JobStatus.PENDING,
        nullable=False,
        index=True,
    )

    # Retry tracking
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=3, nullable=False)

    # Timing
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Result
    result: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_traceback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Worker info
    worker_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Relationship
    document: Mapped["Document"] = relationship("Document", back_populates="jobs")


class ValidationEvent(Base):
    """
    Immutable audit trail for validation actions (Section 15.5).

    Records all human interactions with document validation.
    """

    __tablename__ = "validation_events"

    document_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    match_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.matches.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Who performed the action
    user_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    user_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    user_roles: Mapped[Optional[list]] = mapped_column(ARRAY(String), nullable=True)

    # What was done
    action: Mapped[ValidationAction] = mapped_column(Enum(ValidationAction), nullable=False)
    field_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    before_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Additional context
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    # Request context (for audit)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    trace_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Relationship
    document: Mapped["Document"] = relationship("Document", back_populates="validation_events")

    __table_args__ = (
        Index("ix_validation_events_user_action", "user_id", "action"),
        Index("ix_validation_events_created", "created_at"),
        {"schema": "app"},
    )


class SystemConfig(Base):
    """
    System configuration table for runtime settings.

    Stores configurable thresholds and settings (Section 6.4).
    """

    __tablename__ = "system_config"

    config_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    config_value: Mapped[str] = mapped_column(Text, nullable=False)
    value_type: Mapped[str] = mapped_column(String(20), default="string", nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Who last modified
    modified_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    __table_args__ = (
        Index("ix_system_config_key", "config_key"),
        {"schema": "app"},
    )


class CorrectionMemory(Base):
    """
    Stores human corrections for learning (Section 6.5).

    Used to improve matching accuracy over time.
    """

    __tablename__ = "correction_memory"

    # What was corrected
    field_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    original_value: Mapped[str] = mapped_column(Text, nullable=False)
    corrected_value: Mapped[str] = mapped_column(Text, nullable=False)

    # Reference link
    reference_id: Mapped[Optional[UUID]] = mapped_column(PGUUID(as_uuid=True), nullable=True)

    # Source document
    document_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.documents.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Embeddings for similarity
    original_embedding: Mapped[Optional[list]] = mapped_column(Vector(384), nullable=True)
    corrected_embedding: Mapped[Optional[list]] = mapped_column(Vector(384), nullable=True)

    # Usage count (how often this correction was applied)
    usage_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Who made the correction
    corrected_by: Mapped[str] = mapped_column(String(100), nullable=False)

    __table_args__ = (
        Index("ix_correction_memory_field_original", "field_type", "original_value"),
        {"schema": "app"},
    )
