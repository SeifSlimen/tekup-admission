"""Semantic matching algorithm using pgvector.

Performs top-k cosine similarity search against reference curriculum.
Integrates Correction Memory for learning from human corrections (Section 6.5).
"""

import logging
from dataclasses import dataclass, field
from typing import Optional
from uuid import UUID

from app.core.config import settings
from app.services.database import get_database_service
from app.services.embedding import get_embedding_service

logger = logging.getLogger(__name__)


@dataclass
class MatchCandidate:
    """A potential match from similarity search."""

    course_id: UUID
    course_title: str
    course_code: str | None
    program: str
    similarity: float  # 0-1 cosine similarity
    rank: int


@dataclass
class CorrectionInfo:
    """Information about applied correction memory."""

    correction_id: UUID
    action: str  # "auto_apply", "boost", "none"
    similarity: float
    confidence_boost: float
    corrected_course_id: Optional[UUID] = None
    corrected_course_title: Optional[str] = None
    explanation: str = ""


@dataclass
class MatchResult:
    """Result of matching an extracted subject."""

    subject_text: str
    subject_embedding: list[float]
    best_match: MatchCandidate | None
    alternatives: list[MatchCandidate]
    has_matches: bool
    is_cold_start: bool  # True if curriculum DB is empty
    # Correction memory integration
    correction_applied: Optional[CorrectionInfo] = None
    history_boost: float = 50.0  # Default neutral, updated by correction memory


class MatchingService:
    """Service for semantic matching of subjects to curriculum.

    Uses pgvector for efficient nearest-neighbor search.
    Top-k defaults to 5 per Section 10.
    
    Integrates Correction Memory (Section 6.5):
    - First queries corrections for similar patterns
    - >98% similarity: Auto-apply correction
    - 90-98% similarity: Boost confidence score
    """

    def __init__(self) -> None:
        """Initialize matching service."""
        self.embedding_service = get_embedding_service()
        self.database = get_database_service()
        self.top_k = settings.MATCH_TOP_K if hasattr(settings, "MATCH_TOP_K") else 5

    async def match_subject(
        self,
        subject_text: str,
        field_type: str = "subject",
        program: Optional[str] = None,
    ) -> MatchResult:
        """Match an extracted subject to reference curriculum.

        Args:
            subject_text: Normalized subject text from OCR
            field_type: Type of field for correction memory lookup
            program: Optional program context for scoped matching

        Returns:
            MatchResult with best match and alternatives
        """
        # Generate embedding for the subject
        subject_embedding = self.embedding_service.embed_text(subject_text)

        # ===============================
        # Step 1: Query Correction Memory
        # ===============================
        correction_info = await self._check_correction_memory(
            subject_embedding, field_type, program
        )

        # If auto-apply, use the correction directly
        if correction_info and correction_info.action == "auto_apply":
            logger.info(
                f"Auto-applying correction for '{subject_text[:50]}...' -> {correction_info.corrected_course_title}"
            )
            # Create a synthetic match from the correction
            if correction_info.corrected_course_id:
                corrected_match = await self._get_course_by_id(correction_info.corrected_course_id)
                if corrected_match:
                    return MatchResult(
                        subject_text=subject_text,
                        subject_embedding=subject_embedding,
                        best_match=corrected_match,
                        alternatives=[],
                        has_matches=True,
                        is_cold_start=False,
                        correction_applied=correction_info,
                        history_boost=100.0,  # Max boost for auto-applied corrections
                    )

        # ===============================
        # Step 2: Check Curriculum Exists
        # ===============================
        curriculum_count = await self._get_curriculum_count()
        if curriculum_count == 0:
            logger.warning("Cold start: No curriculum in database")
            return MatchResult(
                subject_text=subject_text,
                subject_embedding=subject_embedding,
                best_match=None,
                alternatives=[],
                has_matches=False,
                is_cold_start=True,
            )

        # ===============================
        # Step 3: Standard Similarity Search
        # ===============================
        candidates = await self._search_similar(subject_embedding, self.top_k)

        if not candidates:
            return MatchResult(
                subject_text=subject_text,
                subject_embedding=subject_embedding,
                best_match=None,
                alternatives=[],
                has_matches=False,
                is_cold_start=False,
            )

        # Best match is first candidate
        best_match = candidates[0]
        alternatives = candidates[1:] if len(candidates) > 1 else []

        # Calculate history boost based on correction memory
        history_boost = 50.0  # Neutral default
        if correction_info and correction_info.action == "boost":
            # Boost applies confidence points (integrated in confidence scorer)
            history_boost = 50.0 + correction_info.confidence_boost
            logger.debug(
                f"Correction boost applied: +{correction_info.confidence_boost} points"
            )

        return MatchResult(
            subject_text=subject_text,
            subject_embedding=subject_embedding,
            best_match=best_match,
            alternatives=alternatives,
            has_matches=True,
            is_cold_start=False,
            correction_applied=correction_info,
            history_boost=history_boost,
        )

    async def match_subjects_batch(
        self,
        subjects: list[str],
        field_type: str = "subject",
        program: Optional[str] = None,
    ) -> list[MatchResult]:
        """Match multiple subjects in batch.

        Args:
            subjects: List of normalized subject texts
            field_type: Type of field for correction memory lookup
            program: Optional program context

        Returns:
            List of MatchResults
        """
        results = []
        for subject in subjects:
            result = await self.match_subject(subject, field_type, program)
            results.append(result)
        return results

    async def _check_correction_memory(
        self,
        embedding: list[float],
        field_type: str,
        program: Optional[str],
    ) -> Optional[CorrectionInfo]:
        """Query correction memory for matching corrections.
        
        Returns CorrectionInfo if a relevant correction is found.
        """
        from sqlalchemy import text

        embedding_str = "[" + ",".join(str(x) for x in embedding) + "]"

        # Query for similar corrections
        query = text("""
            SELECT
                c.id,
                c.corrected_course_id,
                rc.title as corrected_course_title,
                c.correction_type,
                1 - (ce.embedding <=> :embedding::vector) as similarity,
                at.correction_auto_apply,
                at.correction_boost_min,
                at.correction_boost_max,
                at.correction_boost_value
            FROM app.corrections c
            JOIN app.correction_embeddings ce ON ce.correction_id = c.id
            LEFT JOIN app.reference_courses rc ON rc.id = c.corrected_course_id
            LEFT JOIN app.admin_thresholds at ON (
                (at.program = c.program OR at.program IS NULL)
                AND (at.field_type = c.field_type OR at.field_type IS NULL)
            )
            WHERE c.is_active = true
              AND c.field_type = :field_type
              AND ce.embedding_type = 'original'
              AND (c.program IS NULL OR c.program = :program)
            ORDER BY ce.embedding <=> :embedding::vector
            LIMIT 1
        """)

        async with self.database._engine.begin() as conn:
            result = await conn.execute(
                query,
                {
                    "embedding": embedding_str,
                    "field_type": field_type,
                    "program": program,
                },
            )
            row = result.fetchone()

        if not row:
            return None

        correction_id = row[0]
        corrected_course_id = row[1]
        corrected_course_title = row[2]
        correction_type = row[3]
        similarity = float(row[4])
        similarity_pct = similarity * 100

        # Get thresholds (with defaults)
        auto_apply = row[5] if row[5] else 98.0
        boost_min = row[6] if row[6] else 90.0
        boost_max = row[7] if row[7] else 98.0
        boost_value = row[8] if row[8] else 10.0

        # Determine action based on thresholds
        if similarity_pct >= auto_apply:
            return CorrectionInfo(
                correction_id=correction_id,
                action="auto_apply",
                similarity=similarity,
                confidence_boost=0.0,
                corrected_course_id=corrected_course_id,
                corrected_course_title=corrected_course_title,
                explanation=f"Auto-applied correction (similarity: {similarity_pct:.1f}%)",
            )
        elif similarity_pct >= boost_min:
            return CorrectionInfo(
                correction_id=correction_id,
                action="boost",
                similarity=similarity,
                confidence_boost=boost_value,
                corrected_course_id=corrected_course_id,
                corrected_course_title=corrected_course_title,
                explanation=f"Confidence boosted by {boost_value} points (similarity: {similarity_pct:.1f}%)",
            )
        else:
            return None

    async def _get_course_by_id(self, course_id: UUID) -> Optional[MatchCandidate]:
        """Get a course by ID for correction auto-apply."""
        from sqlalchemy import text

        query = text("""
            SELECT id, title, course_code, program
            FROM app.reference_courses
            WHERE id = :course_id AND is_active = true
        """)

        async with self.database._engine.begin() as conn:
            result = await conn.execute(query, {"course_id": course_id})
            row = result.fetchone()

        if not row:
            return None

        return MatchCandidate(
            course_id=row[0],
            course_title=row[1],
            course_code=row[2],
            program=row[3],
            similarity=1.0,  # Perfect match (correction applied)
            rank=1,
        )

    async def _get_curriculum_count(self) -> int:
        """Get count of active courses in curriculum."""
        from sqlalchemy import text
        query = text("""
            SELECT COUNT(*) as cnt
            FROM app.reference_courses
            WHERE is_active = true
        """)
        async with self.database._engine.begin() as conn:
            result = await conn.execute(query)
            row = result.fetchone()
            return row[0] if row else 0

    async def _search_similar(
        self, embedding: list[float], top_k: int
    ) -> list[MatchCandidate]:
        """Search for similar courses using pgvector.

        Args:
            embedding: Query embedding (384 dims)
            top_k: Number of results to return

        Returns:
            List of MatchCandidates ordered by similarity
        """
        from sqlalchemy import text

        # Use parameterized query to avoid SQL injection
        query = text("""
            SELECT
                rc.id,
                rc.title,
                rc.course_code,
                rc.program,
                1 - (rce.embedding <=> :embedding::vector) as similarity
            FROM app.reference_course_embeddings rce
            JOIN app.reference_courses rc ON rc.id = rce.course_id
            WHERE rc.is_active = true
            ORDER BY rce.embedding <=> :embedding::vector
            LIMIT :top_k
        """)

        # Convert embedding to pgvector format
        embedding_str = "[" + ",".join(str(x) for x in embedding) + "]"

        async with self.database._engine.begin() as conn:
            result = await conn.execute(query, {"embedding": embedding_str, "top_k": top_k})
            rows = result.fetchall()

        candidates = []
        for rank, row in enumerate(rows, 1):
            candidates.append(
                MatchCandidate(
                    course_id=row[0],
                    course_title=row[1],
                    course_code=row[2],
                    program=row[3],
                    similarity=float(row[4]),
                    rank=rank,
                )
            )

        return candidates


# Singleton instance
_matching_service: MatchingService | None = None


def get_matching_service() -> MatchingService:
    """Get singleton matching service instance."""
    global _matching_service
    if _matching_service is None:
        _matching_service = MatchingService()
    return _matching_service
