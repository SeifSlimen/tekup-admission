"""Reference Curriculum models for semantic matching.

Stores course metadata and embeddings for pgvector similarity search.
"""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class ReferenceCourse(Base):
    """Reference curriculum course for matching extracted subjects."""

    __tablename__ = "reference_courses"
    __table_args__ = {"schema": "app"}

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    program: Mapped[str] = mapped_column(String(100), nullable=False)
    department: Mapped[str | None] = mapped_column(String(100), nullable=True)
    course_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    title_en: Mapped[str | None] = mapped_column(String(500), nullable=True)
    title_fr: Mapped[str | None] = mapped_column(String(500), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    credits: Mapped[float | None] = mapped_column(Float, nullable=True)
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    academic_year: Mapped[str | None] = mapped_column(String(20), nullable=True)
    semester: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Relationships
    embeddings: Mapped[list["ReferenceCourseEmbedding"]] = relationship(
        "ReferenceCourseEmbedding", back_populates="course", cascade="all, delete-orphan"
    )


class ReferenceCourseEmbedding(Base):
    """Vector embedding for a reference course (384 dims for MiniLM)."""

    __tablename__ = "reference_course_embeddings"
    __table_args__ = {"schema": "app"}

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    course_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("app.reference_courses.id", ondelete="CASCADE"), nullable=False
    )
    # Note: pgvector column handled via raw SQL in queries
    embedding_source: Mapped[str] = mapped_column(String(50), nullable=False, default="title")
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Relationships
    course: Mapped["ReferenceCourse"] = relationship("ReferenceCourse", back_populates="embeddings")


class Match(Base):
    """Match result linking extraction to reference course with confidence."""

    __tablename__ = "matches"
    __table_args__ = {"schema": "app"}

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    extraction_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("app.extractions.id", ondelete="CASCADE"), nullable=False
    )
    matched_course_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("app.reference_courses.id", ondelete="SET NULL"), nullable=True
    )
    alternatives: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Confidence components (explainable)
    score_ocr: Mapped[float | None] = mapped_column(Float, nullable=True)
    score_semantic: Mapped[float | None] = mapped_column(Float, nullable=True)
    score_history: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_tier: Mapped[str] = mapped_column(String(20), nullable=False)

    # Review tracking
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_by: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("app.users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    manual_override_course_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("app.reference_courses.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Relationships
    matched_course: Mapped["ReferenceCourse | None"] = relationship(
        "ReferenceCourse", foreign_keys=[matched_course_id]
    )
    verifier: Mapped["User | None"] = relationship("User", foreign_keys=[verified_by])
