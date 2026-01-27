"""
Matching and similarity search endpoints.

Handles vector similarity search for academic equivalence matching.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.core.config import settings

router = APIRouter()


class MatchCandidate(BaseModel):
    """A potential match with confidence score."""

    id: UUID
    name: str
    similarity: float
    confidence_tier: str  # high, medium, low
    metadata: dict | None = None


class MatchRequest(BaseModel):
    """Request for matching an extracted entity."""

    query: str
    entity_type: str  # institution, program, subject
    limit: int = 10
    threshold: float = 0.0


class MatchResponse(BaseModel):
    """Response containing match results."""

    query: str
    entity_type: str
    candidates: List[MatchCandidate]
    best_match: MatchCandidate | None
    processing_time_ms: float


@router.post("/find", response_model=MatchResponse)
async def find_matches(request: MatchRequest) -> MatchResponse:
    """
    Find matching entities using vector similarity search.

    Searches the appropriate reference table based on entity_type:
    - institution: Search institutions table
    - program: Search programs table
    - subject: Search subjects table

    Returns candidates sorted by similarity with confidence tiers.
    """
    # TODO: Implement vector search
    # 1. Generate embedding for query
    # 2. Search pgvector for similar embeddings
    # 3. Apply confidence tiers
    # 4. Return sorted results

    return MatchResponse(
        query=request.query,
        entity_type=request.entity_type,
        candidates=[],
        best_match=None,
        processing_time_ms=0.0,
    )


@router.post("/institutions")
async def match_institutions(
    query: str,
    country: str | None = None,
    limit: int = Query(default=10, le=50),
) -> dict:
    """
    Match institution names against reference data.

    Optionally filter by country.
    """
    # TODO: Implement institution matching
    return {
        "query": query,
        "country": country,
        "results": [],
    }


@router.post("/programs")
async def match_programs(
    query: str,
    institution_id: UUID | None = None,
    degree_level: str | None = None,
    limit: int = Query(default=10, le=50),
) -> dict:
    """
    Match academic program names against reference data.

    Optionally filter by institution or degree level.
    """
    # TODO: Implement program matching
    return {
        "query": query,
        "institution_id": str(institution_id) if institution_id else None,
        "degree_level": degree_level,
        "results": [],
    }


@router.post("/subjects")
async def match_subjects(
    query: str,
    program_id: UUID | None = None,
    limit: int = Query(default=10, le=50),
) -> dict:
    """
    Match subject/course names against reference data.

    Optionally filter by program.
    """
    # TODO: Implement subject matching
    return {
        "query": query,
        "program_id": str(program_id) if program_id else None,
        "results": [],
    }


@router.post("/full-application")
async def match_full_application(
    institution_name: str,
    program_name: str,
    subjects: List[str],
    grades: dict | None = None,
) -> dict:
    """
    Run full matching pipeline for an application.

    Matches all extracted entities and computes overall confidence.
    """
    # TODO: Implement full matching pipeline
    high_threshold = settings.CONFIDENCE_HIGH_THRESHOLD
    medium_threshold = settings.CONFIDENCE_MEDIUM_THRESHOLD

    return {
        "institution": {
            "query": institution_name,
            "match": None,
            "confidence": 0.0,
            "tier": "low",
        },
        "program": {
            "query": program_name,
            "match": None,
            "confidence": 0.0,
            "tier": "low",
        },
        "subjects": [],
        "overall_confidence": 0.0,
        "overall_tier": "low",
        "thresholds": {
            "high": high_threshold,
            "medium": medium_threshold,
        },
    }


@router.get("/thresholds")
async def get_thresholds() -> dict:
    """
    Get current confidence thresholds.
    """
    return {
        "high": settings.CONFIDENCE_HIGH_THRESHOLD,
        "medium": settings.CONFIDENCE_MEDIUM_THRESHOLD,
        "tiers": {
            "high": f">= {settings.CONFIDENCE_HIGH_THRESHOLD * 100}%",
            "medium": f"{settings.CONFIDENCE_MEDIUM_THRESHOLD * 100}% - {settings.CONFIDENCE_HIGH_THRESHOLD * 100}%",
            "low": f"< {settings.CONFIDENCE_MEDIUM_THRESHOLD * 100}%",
        },
    }
