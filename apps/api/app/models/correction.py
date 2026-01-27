"""Correction Memory models for learning from human corrections.

Implements Section 6.5 - Correction Memory mechanism.
"""

from datetime import datetime, date
from typing import Optional
from uuid import UUID

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector

from app.db.base import Base


class Correction(Base):
    """Human correction for matching improvement.
    
    Stores corrections made by admission officers/admins to improve
    future matching accuracy via similarity search.
    """

    __tablename__ = "corrections"

    # Source match that was corrected
    match_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.matches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    document_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.documents.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Original values
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    original_course_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.reference_courses.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Corrected values
    corrected_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    corrected_course_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.reference_courses.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Classification
    correction_type: Mapped[str] = mapped_column(String(50), nullable=False)  # text, course, grade, reject
    field_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)  # subject, grade, institution
    program: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)

    # Status and quality
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    usage_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    success_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Audit
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    verified_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    embeddings: Mapped[list["CorrectionEmbedding"]] = relationship(
        "CorrectionEmbedding", back_populates="correction", cascade="all, delete-orphan"
    )


class CorrectionEmbedding(Base):
    """Vector embedding for correction similarity search.
    
    Stores both original and corrected text embeddings for matching.
    """

    __tablename__ = "correction_embeddings"

    correction_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("app.corrections.id", ondelete="CASCADE"),
        nullable=False,
    )
    embedding_type: Mapped[str] = mapped_column(String(50), nullable=False)  # original, corrected
    embedding: Mapped[list] = mapped_column(Vector(384), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)

    # Relationships
    correction: Mapped["Correction"] = relationship("Correction", back_populates="embeddings")


class AdminThreshold(Base):
    """Configurable thresholds per program/field.
    
    Allows admins to tune confidence thresholds and correction
    memory behavior for specific programs or field types.
    """

    __tablename__ = "admin_thresholds"

    # Scope (NULL = global default)
    program: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    field_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Confidence tier thresholds (Section 6.4)
    threshold_high: Mapped[float] = mapped_column(Float, default=85.0, nullable=False)
    threshold_medium: Mapped[float] = mapped_column(Float, default=60.0, nullable=False)

    # Correction memory thresholds (Section 6.5)
    correction_auto_apply: Mapped[float] = mapped_column(Float, default=98.0, nullable=False)
    correction_boost_min: Mapped[float] = mapped_column(Float, default=90.0, nullable=False)
    correction_boost_max: Mapped[float] = mapped_column(Float, default=98.0, nullable=False)
    correction_boost_value: Mapped[float] = mapped_column(Float, default=10.0, nullable=False)

    # Audit sampling
    audit_sample_rate: Mapped[float] = mapped_column(Float, default=0.05, nullable=False)

    # Audit
    modified_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)


class DailyMetric(Base):
    """Aggregated daily metrics for monitoring.
    
    Tracks system performance and correction memory effectiveness.
    """

    __tablename__ = "daily_metrics"

    metric_date: Mapped[date] = mapped_column(Date, nullable=False)
    program: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Volume metrics
    documents_processed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    matches_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    corrections_applied: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Tier distribution
    tier_high_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tier_medium_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tier_low_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Quality metrics
    avg_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    avg_ocr_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    avg_semantic_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Validation metrics
    validations_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    validations_approved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    validations_corrected: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    validations_rejected: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Correction memory effectiveness
    corrections_auto_applied: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    corrections_boosted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
