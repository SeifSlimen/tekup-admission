"""Semantic matching algorithm using pgvector.

Performs top-k cosine similarity search against reference curriculum.
"""

import logging
from dataclasses import dataclass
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
class MatchResult:
    """Result of matching an extracted subject."""

    subject_text: str
    subject_embedding: list[float]
    best_match: MatchCandidate | None
    alternatives: list[MatchCandidate]
    has_matches: bool
    is_cold_start: bool  # True if curriculum DB is empty


class MatchingService:
    """Service for semantic matching of subjects to curriculum.

    Uses pgvector for efficient nearest-neighbor search.
    Top-k defaults to 5 per Section 10.
    """

    def __init__(self) -> None:
        """Initialize matching service."""
        self.embedding_service = get_embedding_service()
        self.database = get_database_service()
        self.top_k = settings.MATCH_TOP_K if hasattr(settings, "MATCH_TOP_K") else 5

    async def match_subject(self, subject_text: str) -> MatchResult:
        """Match an extracted subject to reference curriculum.

        Args:
            subject_text: Normalized subject text from OCR

        Returns:
            MatchResult with best match and alternatives
        """
        # Generate embedding for the subject
        subject_embedding = self.embedding_service.embed_text(subject_text)

        # Check if curriculum exists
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

        # Query pgvector for top-k similar courses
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

        return MatchResult(
            subject_text=subject_text,
            subject_embedding=subject_embedding,
            best_match=best_match,
            alternatives=alternatives,
            has_matches=True,
            is_cold_start=False,
        )

    async def match_subjects_batch(
        self, subjects: list[str]
    ) -> list[MatchResult]:
        """Match multiple subjects in batch.

        Args:
            subjects: List of normalized subject texts

        Returns:
            List of MatchResults
        """
        results = []
        for subject in subjects:
            result = await self.match_subject(subject)
            results.append(result)
        return results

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
