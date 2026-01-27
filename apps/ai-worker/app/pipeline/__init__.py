"""Pipeline module for document processing.

This package contains the document processing pipeline:
- normalize: PDF/image normalization
- preprocess: Image quality checks and preprocessing
- ocr: PaddleOCR table extraction
- output: Extraction result schema and persistence
- matching: Semantic matching with pgvector
- confidence: Confidence scoring and tiering
"""

from app.pipeline.confidence import (
    ConfidenceBreakdown,
    ConfidenceScorer,
    ConfidenceTier,
    get_confidence_scorer,
)
from app.pipeline.matching import (
    MatchCandidate,
    MatchingService,
    MatchResult,
    get_matching_service,
)
from app.pipeline.normalize import (
    DocumentNormalizer,
    NormalizedPage,
    NormalizationResult,
)
from app.pipeline.ocr import (
    BoundingBox,
    OCRCell,
    OCRExtractor,
    TableExtractionResult,
    TableRow,
)
from app.pipeline.output import (
    ExtractionOutputBuilder,
    ExtractionResult,
    ExtractionRow,
    PageExtraction,
)
from app.pipeline.preprocess import (
    ImagePreprocessor,
    QualityCheckResult,
    QualityIssue,
)

__all__ = [
    # Normalize
    "DocumentNormalizer",
    "NormalizedPage",
    "NormalizationResult",
    # Preprocess
    "ImagePreprocessor",
    "QualityCheckResult",
    "QualityIssue",
    # OCR
    "OCRExtractor",
    "BoundingBox",
    "OCRCell",
    "TableRow",
    "TableExtractionResult",
    # Output
    "ExtractionOutputBuilder",
    "ExtractionResult",
    "ExtractionRow",
    "PageExtraction",
    # Matching
    "MatchingService",
    "MatchResult",
    "MatchCandidate",
    "get_matching_service",
    # Confidence
    "ConfidenceScorer",
    "ConfidenceBreakdown",
    "ConfidenceTier",
    "get_confidence_scorer",
]
