"""Confidence scoring for match results.

Combines multiple signals into explainable confidence score and tier.
Per Section 6.4 and Section 9 Step 6.
"""

import logging
from dataclasses import dataclass
from enum import Enum

from app.core.config import settings
from app.pipeline.matching import MatchResult

logger = logging.getLogger(__name__)


class ConfidenceTier(str, Enum):
    """Confidence tiers per Section 6.4."""

    HIGH = "HIGH"      # >= 85%
    MEDIUM = "MEDIUM"  # 60-84%
    LOW = "LOW"        # < 60%


@dataclass
class ConfidenceBreakdown:
    """Explainable confidence score breakdown."""

    # Component scores (0-100)
    score_ocr: float
    score_semantic: float
    score_history: float

    # Weights
    weight_ocr: float
    weight_semantic: float
    weight_history: float

    # Final score and tier
    confidence: float
    tier: ConfidenceTier

    # Explanation
    explanation: str

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "score_ocr": round(self.score_ocr, 2),
            "score_semantic": round(self.score_semantic, 2),
            "score_history": round(self.score_history, 2),
            "weight_ocr": self.weight_ocr,
            "weight_semantic": self.weight_semantic,
            "weight_history": self.weight_history,
            "confidence": round(self.confidence, 2),
            "tier": self.tier.value,
            "explanation": self.explanation,
        }


class ConfidenceScorer:
    """Computes confidence scores for match results.

    Formula: confidence = w_ocr * S_ocr + w_semantic * S_semantic + w_history * S_history

    Default weights (configurable):
    - OCR quality: 20%
    - Semantic similarity: 60%
    - Historical accuracy: 20%
    """

    # Default weights
    WEIGHT_OCR = 0.20
    WEIGHT_SEMANTIC = 0.60
    WEIGHT_HISTORY = 0.20

    # Tier thresholds (Section 6.4)
    THRESHOLD_HIGH = 85.0
    THRESHOLD_MEDIUM = 60.0

    def __init__(
        self,
        weight_ocr: float | None = None,
        weight_semantic: float | None = None,
        weight_history: float | None = None,
    ) -> None:
        """Initialize confidence scorer.

        Args:
            weight_ocr: Weight for OCR quality (default 0.20)
            weight_semantic: Weight for semantic similarity (default 0.60)
            weight_history: Weight for historical accuracy (default 0.20)
        """
        self.weight_ocr = weight_ocr or self.WEIGHT_OCR
        self.weight_semantic = weight_semantic or self.WEIGHT_SEMANTIC
        self.weight_history = weight_history or self.WEIGHT_HISTORY

        # Normalize weights to sum to 1
        total = self.weight_ocr + self.weight_semantic + self.weight_history
        if total != 1.0:
            self.weight_ocr /= total
            self.weight_semantic /= total
            self.weight_history /= total

    def compute(
        self,
        match_result: MatchResult,
        ocr_confidence: float,
        history_boost: float = 50.0,  # Default neutral (Phase 5 will override)
    ) -> ConfidenceBreakdown:
        """Compute confidence score and tier.

        Args:
            match_result: Result from matching service
            ocr_confidence: OCR quality score (0-100) from Phase 3
            history_boost: Historical accuracy boost (0-100), default 50 (neutral)

        Returns:
            ConfidenceBreakdown with scores and tier
        """
        # Calculate component scores (normalized to 0-100)
        score_ocr = min(100.0, max(0.0, ocr_confidence))

        # Semantic score from cosine similarity (0-1 -> 0-100)
        if match_result.has_matches and match_result.best_match:
            score_semantic = match_result.best_match.similarity * 100
        else:
            score_semantic = 0.0

        # History score (Phase 5 Correction Memory will provide this)
        score_history = min(100.0, max(0.0, history_boost))

        # Cold start penalty
        if match_result.is_cold_start:
            # No curriculum = very low confidence
            score_semantic = 0.0
            explanation = "Cold start: No reference curriculum available"
        elif not match_result.has_matches:
            explanation = "No matching courses found in curriculum"
        else:
            best = match_result.best_match
            explanation = (
                f"Best match: {best.course_title} "
                f"(similarity: {best.similarity:.2%})"
            )

        # Compute weighted confidence
        confidence = (
            self.weight_ocr * score_ocr
            + self.weight_semantic * score_semantic
            + self.weight_history * score_history
        )

        # Determine tier
        if confidence >= self.THRESHOLD_HIGH:
            tier = ConfidenceTier.HIGH
        elif confidence >= self.THRESHOLD_MEDIUM:
            tier = ConfidenceTier.MEDIUM
        else:
            tier = ConfidenceTier.LOW

        return ConfidenceBreakdown(
            score_ocr=score_ocr,
            score_semantic=score_semantic,
            score_history=score_history,
            weight_ocr=self.weight_ocr,
            weight_semantic=self.weight_semantic,
            weight_history=self.weight_history,
            confidence=confidence,
            tier=tier,
            explanation=explanation,
        )

    def compute_batch(
        self,
        match_results: list[MatchResult],
        ocr_confidences: list[float],
        history_boosts: list[float] | None = None,
    ) -> list[ConfidenceBreakdown]:
        """Compute confidence for multiple matches.

        Args:
            match_results: List of match results
            ocr_confidences: List of OCR confidence scores
            history_boosts: Optional list of history boosts

        Returns:
            List of ConfidenceBreakdowns
        """
        if history_boosts is None:
            history_boosts = [50.0] * len(match_results)

        return [
            self.compute(mr, ocr, hist)
            for mr, ocr, hist in zip(match_results, ocr_confidences, history_boosts)
        ]


# Default scorer instance
_confidence_scorer: ConfidenceScorer | None = None


def get_confidence_scorer() -> ConfidenceScorer:
    """Get default confidence scorer instance."""
    global _confidence_scorer
    if _confidence_scorer is None:
        _confidence_scorer = ConfidenceScorer()
    return _confidence_scorer
