"""Database service for updating document status and storing extractions.

Uses async SQLAlchemy for PostgreSQL operations.
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import AsyncGenerator
from uuid import UUID

from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

logger = logging.getLogger(__name__)

# Create async engine
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_pre_ping=True,
)

# Session factory
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class DatabaseService:
    """Service for database operations."""

    def __init__(self) -> None:
        """Initialize database service."""
        self.engine = engine
        self.session_factory = async_session_factory

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        """Get a database session context manager."""
        async with self.session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def update_document_status(
        self,
        document_id: UUID,
        status: str,
        page_count: int | None = None,
        language: str | None = None,
        overall_confidence: float | None = None,
        confidence_tier: str | None = None,
        error_message: str | None = None,
        error_code: str | None = None,
    ) -> None:
        """Update document status and metadata.

        Args:
            document_id: Document UUID
            status: New status (uploaded, queued, processing, needs_review, approved, rejected, failed, unprocessable)
            page_count: Number of pages
            language: Detected language
            overall_confidence: Overall OCR confidence
            confidence_tier: high, medium, or low
            error_message: Error description if failed
            error_code: Error code if failed
        """
        async with self.session() as session:
            # Build update dict
            update_data = {
                "status": status,
                "updated_at": datetime.utcnow(),
            }
            if page_count is not None:
                update_data["page_count"] = page_count
            if language is not None:
                update_data["language"] = language
            if overall_confidence is not None:
                update_data["overall_confidence"] = overall_confidence
            if confidence_tier is not None:
                update_data["confidence_tier"] = confidence_tier
            if error_message is not None:
                update_data["error_message"] = error_message
            if error_code is not None:
                update_data["error_code"] = error_code

            # Execute update
            await session.execute(
                text("""
                    UPDATE app.documents
                    SET status = :status,
                        page_count = COALESCE(:page_count, page_count),
                        language = COALESCE(:language, language),
                        overall_confidence = COALESCE(:overall_confidence, overall_confidence),
                        confidence_tier = COALESCE(:confidence_tier, confidence_tier),
                        error_message = :error_message,
                        error_code = :error_code,
                        updated_at = :updated_at
                    WHERE id = :document_id
                """),
                {
                    "document_id": str(document_id),
                    "status": status,
                    "page_count": page_count,
                    "language": language,
                    "overall_confidence": overall_confidence,
                    "confidence_tier": confidence_tier,
                    "error_message": error_message,
                    "error_code": error_code,
                    "updated_at": datetime.utcnow(),
                },
            )
            logger.info(f"Updated document {document_id} status to {status}")

    async def create_document_page(
        self,
        document_id: UUID,
        page_number: int,
        image_bucket: str,
        image_key: str,
        ocr_text: str | None = None,
        ocr_confidence: float | None = None,
        ocr_layout: dict | None = None,
    ) -> UUID:
        """Create a document page record.

        Args:
            document_id: Parent document UUID
            page_number: Page number (1-indexed)
            image_bucket: MinIO bucket
            image_key: MinIO object key
            ocr_text: Extracted text
            ocr_confidence: OCR confidence score
            ocr_layout: Layout structure JSON

        Returns:
            Created page UUID
        """
        import json as json_lib

        async with self.session() as session:
            result = await session.execute(
                text("""
                    INSERT INTO app.document_pages 
                    (document_id, page_number, image_bucket, image_key, ocr_text, ocr_confidence, ocr_layout)
                    VALUES (:document_id, :page_number, :image_bucket, :image_key, :ocr_text, :ocr_confidence, :ocr_layout)
                    RETURNING id
                """),
                {
                    "document_id": str(document_id),
                    "page_number": page_number,
                    "image_bucket": image_bucket,
                    "image_key": image_key,
                    "ocr_text": ocr_text,
                    "ocr_confidence": ocr_confidence,
                    "ocr_layout": json_lib.dumps(ocr_layout) if ocr_layout else None,
                },
            )
            row = result.fetchone()
            return UUID(row[0])

    async def create_extraction(
        self,
        document_id: UUID,
        field_type: str,
        field_value: str,
        page_number: int | None = None,
        bounding_box: dict | None = None,
        ocr_confidence: float = 0.0,
        subject_name: str | None = None,
        grade_value: str | None = None,
        credits: float | None = None,
        embedding: list[float] | None = None,
    ) -> UUID:
        """Create an extraction record.

        Args:
            document_id: Document UUID
            field_type: Type of extraction (subject, grade, etc.)
            field_value: Extracted value
            page_number: Source page
            bounding_box: Source coordinates
            ocr_confidence: OCR confidence
            subject_name: Parsed subject name
            grade_value: Parsed grade value
            credits: Credit hours
            embedding: Vector embedding (384 dims)

        Returns:
            Created extraction UUID
        """
        import json as json_lib

        async with self.session() as session:
            # Handle embedding vector
            embedding_str = None
            if embedding:
                embedding_str = f"[{','.join(str(x) for x in embedding)}]"

            result = await session.execute(
                text("""
                    INSERT INTO app.extractions
                    (document_id, field_type, field_value, page_number, bounding_box, 
                     ocr_confidence, subject_name, grade_value, credits, embedding)
                    VALUES (:document_id, :field_type, :field_value, :page_number, :bounding_box,
                            :ocr_confidence, :subject_name, :grade_value, :credits, :embedding::vector)
                    RETURNING id
                """),
                {
                    "document_id": str(document_id),
                    "field_type": field_type,
                    "field_value": field_value,
                    "page_number": page_number,
                    "bounding_box": json_lib.dumps(bounding_box) if bounding_box else None,
                    "ocr_confidence": ocr_confidence,
                    "subject_name": subject_name,
                    "grade_value": grade_value,
                    "credits": credits,
                    "embedding": embedding_str,
                },
            )
            row = result.fetchone()
            return UUID(row[0])

    async def update_job_status(
        self,
        job_id: UUID,
        status: str,
        result: dict | None = None,
        error_message: str | None = None,
    ) -> None:
        """Update processing job status.

        Args:
            job_id: Job UUID
            status: New status
            result: Result data
            error_message: Error if failed
        """
        import json as json_lib

        async with self.session() as session:
            now = datetime.utcnow()
            await session.execute(
                text("""
                    UPDATE app.processing_jobs
                    SET status = :status,
                        result = :result,
                        error_message = :error_message,
                        completed_at = CASE WHEN :status IN ('completed', 'failed') THEN :now ELSE completed_at END,
                        updated_at = :now
                    WHERE id = :job_id
                """),
                {
                    "job_id": str(job_id),
                    "status": status,
                    "result": json_lib.dumps(result) if result else None,
                    "error_message": error_message,
                    "now": now,
                },
            )


def get_database_service() -> DatabaseService:
    """Get database service instance."""
    return DatabaseService()
