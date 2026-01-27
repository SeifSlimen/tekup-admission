"""Correction Memory Service for learning from human corrections.

Implements Section 6.5 - Correction Memory mechanism:
- Priority matching with similarity thresholds
- >98% similarity: Auto-apply correction (whitelist)
- 90-98% similarity: Boost confidence score
- Historical accuracy tracking
"""

import logging
import random
from dataclasses import dataclass
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class CorrectionMatch:
    """Result from correction memory search."""

    correction_id: UUID
    original_text: str
    corrected_text: Optional[str]
    corrected_course_id: Optional[UUID]
    corrected_course_title: Optional[str]
    correction_type: str
    similarity: float  # 0-1 cosine similarity
    usage_count: int
    is_verified: bool


@dataclass
class CorrectionResult:
    """Result of applying correction memory to a match."""

    has_correction: bool
    action: str  # "auto_apply", "boost", "none"
    correction: Optional[CorrectionMatch] = None
    confidence_boost: float = 0.0
    explanation: str = ""


@dataclass
class ThresholdConfig:
    """Threshold configuration for matching."""

    threshold_high: float = 85.0
    threshold_medium: float = 60.0
    correction_auto_apply: float = 98.0
    correction_boost_min: float = 90.0
    correction_boost_max: float = 98.0
    correction_boost_value: float = 10.0
    audit_sample_rate: float = 0.05


class CorrectionMemoryService:
    """Service for correction memory operations.
    
    Implements priority matching:
    1. Query corrections table for similar original_text
    2. If similarity >= 98%: Auto-apply correction (whitelist)
    3. If 90% <= similarity < 98%: Add confidence boost
    4. Track usage and effectiveness
    """

    def __init__(self, session: AsyncSession) -> None:
        """Initialize service with database session."""
        self.session = session
        self._threshold_cache: dict[tuple, ThresholdConfig] = {}

    async def get_thresholds(
        self,
        program: Optional[str] = None,
        field_type: Optional[str] = None,
    ) -> ThresholdConfig:
        """Get thresholds for specific program/field or global defaults.
        
        Priority: program+field > program > field > global
        """
        cache_key = (program, field_type)
        if cache_key in self._threshold_cache:
            return self._threshold_cache[cache_key]

        # Try specific combinations in order of specificity
        queries = [
            (program, field_type),
            (program, None),
            (None, field_type),
            (None, None),  # Global default
        ]

        for prog, field in queries:
            if prog is None and field is None:
                # Global default
                query = text("""
                    SELECT threshold_high, threshold_medium, correction_auto_apply,
                           correction_boost_min, correction_boost_max, correction_boost_value,
                           audit_sample_rate
                    FROM app.admin_thresholds
                    WHERE program IS NULL AND field_type IS NULL
                    LIMIT 1
                """)
            elif prog is not None and field is not None:
                query = text("""
                    SELECT threshold_high, threshold_medium, correction_auto_apply,
                           correction_boost_min, correction_boost_max, correction_boost_value,
                           audit_sample_rate
                    FROM app.admin_thresholds
                    WHERE program = :program AND field_type = :field_type
                    LIMIT 1
                """)
            elif prog is not None:
                query = text("""
                    SELECT threshold_high, threshold_medium, correction_auto_apply,
                           correction_boost_min, correction_boost_max, correction_boost_value,
                           audit_sample_rate
                    FROM app.admin_thresholds
                    WHERE program = :program AND field_type IS NULL
                    LIMIT 1
                """)
            else:
                query = text("""
                    SELECT threshold_high, threshold_medium, correction_auto_apply,
                           correction_boost_min, correction_boost_max, correction_boost_value,
                           audit_sample_rate
                    FROM app.admin_thresholds
                    WHERE program IS NULL AND field_type = :field_type
                    LIMIT 1
                """)

            result = await self.session.execute(
                query,
                {"program": prog, "field_type": field} if prog or field else {},
            )
            row = result.fetchone()

            if row:
                config = ThresholdConfig(
                    threshold_high=row[0],
                    threshold_medium=row[1],
                    correction_auto_apply=row[2],
                    correction_boost_min=row[3],
                    correction_boost_max=row[4],
                    correction_boost_value=row[5],
                    audit_sample_rate=row[6],
                )
                self._threshold_cache[cache_key] = config
                return config

        # Fallback to hardcoded defaults
        return ThresholdConfig()

    async def search_corrections(
        self,
        text_embedding: list[float],
        field_type: str,
        program: Optional[str] = None,
        top_k: int = 5,
    ) -> list[CorrectionMatch]:
        """Search for similar corrections using pgvector.
        
        Args:
            text_embedding: 384-dim embedding of the input text
            field_type: Type of field (subject, grade, etc.)
            program: Optional program for scoped matching
            top_k: Number of results to return
            
        Returns:
            List of CorrectionMatch ordered by similarity
        """
        # Build parameterized query
        embedding_str = "[" + ",".join(str(x) for x in text_embedding) + "]"

        query = text("""
            SELECT
                c.id,
                c.original_text,
                c.corrected_text,
                c.corrected_course_id,
                rc.title as corrected_course_title,
                c.correction_type,
                1 - (ce.embedding <=> :embedding::vector) as similarity,
                c.usage_count,
                c.is_verified
            FROM app.corrections c
            JOIN app.correction_embeddings ce ON ce.correction_id = c.id
            LEFT JOIN app.reference_courses rc ON rc.id = c.corrected_course_id
            WHERE c.is_active = true
              AND c.field_type = :field_type
              AND ce.embedding_type = 'original'
              AND (c.program IS NULL OR c.program = :program)
            ORDER BY ce.embedding <=> :embedding::vector
            LIMIT :top_k
        """)

        result = await self.session.execute(
            query,
            {
                "embedding": embedding_str,
                "field_type": field_type,
                "program": program,
                "top_k": top_k,
            },
        )
        rows = result.fetchall()

        return [
            CorrectionMatch(
                correction_id=row[0],
                original_text=row[1],
                corrected_text=row[2],
                corrected_course_id=row[3],
                corrected_course_title=row[4],
                correction_type=row[5],
                similarity=float(row[6]),
                usage_count=row[7],
                is_verified=row[8],
            )
            for row in rows
        ]

    async def apply_correction_memory(
        self,
        text_embedding: list[float],
        field_type: str,
        program: Optional[str] = None,
    ) -> CorrectionResult:
        """Apply correction memory to a match attempt.
        
        This is the main entry point for correction memory integration.
        
        Args:
            text_embedding: 384-dim embedding of extracted text
            field_type: Type of field being matched
            program: Optional program context
            
        Returns:
            CorrectionResult with action and boost information
        """
        # Get applicable thresholds
        thresholds = await self.get_thresholds(program, field_type)

        # Search for similar corrections
        corrections = await self.search_corrections(
            text_embedding=text_embedding,
            field_type=field_type,
            program=program,
            top_k=3,
        )

        if not corrections:
            return CorrectionResult(
                has_correction=False,
                action="none",
                explanation="No matching corrections found",
            )

        best = corrections[0]
        similarity_pct = best.similarity * 100

        # Decision based on similarity thresholds
        if similarity_pct >= thresholds.correction_auto_apply:
            # Auto-apply correction (whitelist)
            await self._increment_usage(best.correction_id)
            return CorrectionResult(
                has_correction=True,
                action="auto_apply",
                correction=best,
                confidence_boost=0.0,  # No boost needed, using correction directly
                explanation=f"Auto-applied correction (similarity: {similarity_pct:.1f}%)",
            )

        elif similarity_pct >= thresholds.correction_boost_min:
            # Boost confidence
            await self._increment_usage(best.correction_id)
            return CorrectionResult(
                has_correction=True,
                action="boost",
                correction=best,
                confidence_boost=thresholds.correction_boost_value,
                explanation=f"Confidence boosted by {thresholds.correction_boost_value} points (similarity: {similarity_pct:.1f}%)",
            )

        else:
            return CorrectionResult(
                has_correction=False,
                action="none",
                correction=best,  # Include for debugging
                explanation=f"Correction found but similarity too low ({similarity_pct:.1f}%)",
            )

    async def _increment_usage(self, correction_id: UUID) -> None:
        """Increment usage count for a correction."""
        query = text("""
            UPDATE app.corrections
            SET usage_count = usage_count + 1, updated_at = now()
            WHERE id = :correction_id
        """)
        await self.session.execute(query, {"correction_id": correction_id})

    async def create_correction(
        self,
        original_text: str,
        original_embedding: list[float],
        corrected_text: Optional[str],
        corrected_course_id: Optional[UUID],
        correction_type: str,
        field_type: str,
        program: Optional[str],
        created_by: str,
        match_id: Optional[UUID] = None,
        document_id: Optional[UUID] = None,
    ) -> UUID:
        """Create a new correction from human feedback.
        
        Args:
            original_text: The original extracted text
            original_embedding: 384-dim embedding of original text
            corrected_text: Corrected text (if text correction)
            corrected_course_id: Correct course ID (if course correction)
            correction_type: Type of correction (text, course, grade, reject)
            field_type: Field type (subject, grade, institution)
            program: Optional program context
            created_by: Keycloak user ID
            match_id: Source match ID
            document_id: Source document ID
            
        Returns:
            UUID of created correction
        """
        # Insert correction
        insert_query = text("""
            INSERT INTO app.corrections
                (original_text, corrected_text, corrected_course_id, correction_type,
                 field_type, program, created_by, match_id, document_id)
            VALUES
                (:original_text, :corrected_text, :corrected_course_id, :correction_type,
                 :field_type, :program, :created_by, :match_id, :document_id)
            RETURNING id
        """)

        result = await self.session.execute(
            insert_query,
            {
                "original_text": original_text,
                "corrected_text": corrected_text,
                "corrected_course_id": corrected_course_id,
                "correction_type": correction_type,
                "field_type": field_type,
                "program": program,
                "created_by": created_by,
                "match_id": match_id,
                "document_id": document_id,
            },
        )
        correction_id = result.scalar()

        # Insert embedding
        embedding_str = "[" + ",".join(str(x) for x in original_embedding) + "]"
        embedding_query = text("""
            INSERT INTO app.correction_embeddings
                (correction_id, embedding_type, embedding, model_name)
            VALUES
                (:correction_id, 'original', :embedding::vector, :model_name)
        """)

        await self.session.execute(
            embedding_query,
            {
                "correction_id": correction_id,
                "embedding": embedding_str,
                "model_name": settings.EMBEDDING_MODEL if hasattr(settings, "EMBEDDING_MODEL") else "paraphrase-multilingual-MiniLM-L12-v2",
            },
        )

        return correction_id

    async def should_audit_sample(
        self,
        program: Optional[str] = None,
        field_type: Optional[str] = None,
    ) -> bool:
        """Determine if a HIGH tier match should be selected for audit.
        
        Uses the configured sample rate (default 5%).
        """
        thresholds = await self.get_thresholds(program, field_type)
        return random.random() < thresholds.audit_sample_rate

    async def get_correction_stats(
        self,
        program: Optional[str] = None,
    ) -> dict:
        """Get correction memory statistics."""
        if program:
            query = text("""
                SELECT
                    COUNT(*) as total_corrections,
                    SUM(usage_count) as total_uses,
                    AVG(usage_count) as avg_uses,
                    COUNT(*) FILTER (WHERE is_verified) as verified_count,
                    COUNT(*) FILTER (WHERE usage_count > 0) as used_count
                FROM app.corrections
                WHERE is_active = true AND program = :program
            """)
            result = await self.session.execute(query, {"program": program})
        else:
            query = text("""
                SELECT
                    COUNT(*) as total_corrections,
                    SUM(usage_count) as total_uses,
                    AVG(usage_count) as avg_uses,
                    COUNT(*) FILTER (WHERE is_verified) as verified_count,
                    COUNT(*) FILTER (WHERE usage_count > 0) as used_count
                FROM app.corrections
                WHERE is_active = true
            """)
            result = await self.session.execute(query)

        row = result.fetchone()
        return {
            "total_corrections": row[0] or 0,
            "total_uses": row[1] or 0,
            "avg_uses": round(row[2] or 0, 2),
            "verified_count": row[3] or 0,
            "used_count": row[4] or 0,
        }
