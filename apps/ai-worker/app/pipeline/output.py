"""Output schema and persistence for extraction results.

Defines the extraction JSON structure and handles persistence.
"""

import json
import logging
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any
from uuid import UUID

from app.core.config import settings
from app.pipeline.ocr import TableRow, TableExtractionResult
from app.pipeline.preprocess import QualityCheckResult, QualityIssue

logger = logging.getLogger(__name__)


@dataclass
class ExtractionRow:
    """A single extracted row with subject and grade."""

    row_index: int
    raw_subject_text: str
    raw_grade_text: str
    normalized_subject: str
    normalized_grade: str
    parsed_grade_value: float | None
    grade_type: str  # "numeric", "letter", "unknown"
    credits: float | None

    # Bounding boxes for traceability (Section 7.3)
    subject_bbox: dict | None
    grade_bbox: dict | None

    # Confidence scores
    ocr_confidence_subject: float
    ocr_confidence_grade: float
    combined_confidence: float

    # Page reference
    page_number: int

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return asdict(self)


@dataclass
class PageExtraction:
    """Extraction results for a single page."""

    page_number: int
    image_key: str
    tables_found: int
    rows: list[ExtractionRow]
    raw_text: str
    overall_confidence: float
    quality_check: dict
    success: bool
    error: str | None = None


@dataclass
class ExtractionResult:
    """Complete extraction result for a document."""

    document_id: str
    extracted_at: str
    page_count: int
    pages: list[PageExtraction]
    total_rows: int
    overall_confidence: float
    detected_language: str
    quality_flags: list[str]
    status: str  # processing, needs_review, unprocessable
    error: str | None = None

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        result = asdict(self)
        # Convert pages properly
        result["pages"] = [
            {
                **p,
                "rows": [r for r in p["rows"]],
            }
            for p in result["pages"]
        ]
        return result

    def to_json(self) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict(), indent=2, default=str)


class ExtractionOutputBuilder:
    """Builds extraction output from pipeline results."""

    # Grade normalization patterns
    GRADE_PATTERNS = {
        "numeric_20": re.compile(r"^(\d{1,2})[.,]?(\d{0,2})(?:/20)?$"),
        "numeric_100": re.compile(r"^(\d{1,3})[.,]?(\d{0,2})(?:/100)?$"),
        "letter": re.compile(r"^([A-Fa-f])([+-])?$"),
    }

    def __init__(self, document_id: UUID) -> None:
        """Initialize builder.

        Args:
            document_id: Document UUID
        """
        self.document_id = document_id
        self.pages: list[PageExtraction] = []
        self.quality_flags: list[str] = []

    def add_page(
        self,
        page_number: int,
        image_key: str,
        table_result: TableExtractionResult,
        quality_check: QualityCheckResult,
    ) -> None:
        """Add a page extraction result.

        Args:
            page_number: Page number (1-indexed)
            image_key: MinIO storage key for page image
            table_result: OCR/table extraction result
            quality_check: Quality assessment result
        """
        # Convert table rows to extraction rows
        rows = []
        for table_row in table_result.rows:
            extraction_row = self._convert_row(table_row, page_number)
            if extraction_row:
                rows.append(extraction_row)

        # Track quality issues
        for issue in quality_check.issues:
            flag = f"page_{page_number}_{issue.value}"
            if flag not in self.quality_flags:
                self.quality_flags.append(flag)

        page = PageExtraction(
            page_number=page_number,
            image_key=image_key,
            tables_found=table_result.tables_found,
            rows=rows,
            raw_text=table_result.raw_text,
            overall_confidence=table_result.overall_confidence,
            quality_check={
                "passed": quality_check.passed,
                "dpi": quality_check.estimated_dpi,
                "blur_score": quality_check.blur_score,
                "issues": [i.value for i in quality_check.issues],
            },
            success=table_result.success,
            error=table_result.error,
        )
        self.pages.append(page)

    def _convert_row(
        self,
        table_row: TableRow,
        page_number: int,
    ) -> ExtractionRow | None:
        """Convert TableRow to ExtractionRow with normalization.

        Args:
            table_row: Raw table row
            page_number: Page number

        Returns:
            ExtractionRow or None if empty
        """
        if not table_row.raw_subject and not table_row.raw_grade:
            return None

        # Normalize subject
        normalized_subject = self._normalize_text(table_row.raw_subject)

        # Normalize and parse grade
        normalized_grade = self._normalize_text(table_row.raw_grade)
        parsed_grade, grade_type = self._parse_grade(normalized_grade)

        # Calculate combined confidence
        confs = [c for c in [table_row.subject_confidence, table_row.grade_confidence] if c > 0]
        combined_conf = sum(confs) / len(confs) if confs else 0.0

        return ExtractionRow(
            row_index=table_row.row_index,
            raw_subject_text=table_row.raw_subject,
            raw_grade_text=table_row.raw_grade,
            normalized_subject=normalized_subject,
            normalized_grade=normalized_grade,
            parsed_grade_value=parsed_grade,
            grade_type=grade_type,
            credits=None,  # Will be extracted in matching phase
            subject_bbox=table_row.subject_bbox.to_dict() if table_row.subject_bbox else None,
            grade_bbox=table_row.grade_bbox.to_dict() if table_row.grade_bbox else None,
            ocr_confidence_subject=table_row.subject_confidence,
            ocr_confidence_grade=table_row.grade_confidence,
            combined_confidence=combined_conf,
            page_number=page_number,
        )

    def _normalize_text(self, text: str) -> str:
        """Normalize text (whitespace, punctuation).

        Args:
            text: Raw text

        Returns:
            Normalized text
        """
        if not text:
            return ""

        # Collapse whitespace
        text = " ".join(text.split())

        # Common OCR fixes
        text = text.replace("|", "l")
        text = text.replace("0", "O") if text.isalpha() else text

        return text.strip()

    def _parse_grade(self, text: str) -> tuple[float | None, str]:
        """Parse grade text to numeric value.

        Args:
            text: Grade text

        Returns:
            Tuple of (numeric value, grade type)
        """
        if not text:
            return None, "unknown"

        text = text.strip()

        # Try numeric /20 format
        match = self.GRADE_PATTERNS["numeric_20"].match(text)
        if match:
            whole = int(match.group(1))
            decimal = match.group(2)
            if decimal:
                value = float(f"{whole}.{decimal}")
            else:
                value = float(whole)
            return value, "numeric"

        # Try letter grade
        match = self.GRADE_PATTERNS["letter"].match(text)
        if match:
            letter = match.group(1).upper()
            modifier = match.group(2) or ""

            # Convert to numeric (approximate)
            letter_values = {"A": 18, "B": 15, "C": 12, "D": 10, "E": 8, "F": 5}
            base = letter_values.get(letter, 10)

            if modifier == "+":
                base += 1
            elif modifier == "-":
                base -= 1

            return float(base), "letter"

        # Try to extract any number
        numbers = re.findall(r"\d+[.,]?\d*", text)
        if numbers:
            try:
                value = float(numbers[0].replace(",", "."))
                return value, "numeric"
            except ValueError:
                pass

        return None, "unknown"

    def build(self) -> ExtractionResult:
        """Build final extraction result.

        Returns:
            ExtractionResult
        """
        # Count total rows
        total_rows = sum(len(p.rows) for p in self.pages)

        # Calculate overall confidence
        all_confs = []
        for page in self.pages:
            if page.overall_confidence > 0:
                all_confs.append(page.overall_confidence)
        overall_conf = sum(all_confs) / len(all_confs) if all_confs else 0.0

        # Detect language (heuristic based on keywords)
        detected_lang = self._detect_language()

        # Determine status
        status = self._determine_status(overall_conf)

        return ExtractionResult(
            document_id=str(self.document_id),
            extracted_at=datetime.utcnow().isoformat(),
            page_count=len(self.pages),
            pages=self.pages,
            total_rows=total_rows,
            overall_confidence=overall_conf,
            detected_language=detected_lang,
            quality_flags=self.quality_flags,
            status=status,
        )

    def _detect_language(self) -> str:
        """Detect document language from extracted text.

        Returns:
            Language code (en or fr)
        """
        all_text = " ".join(p.raw_text.lower() for p in self.pages)

        # French keywords
        french_keywords = ["matière", "note", "coefficient", "unité", "enseignement", "moyenne"]
        # English keywords
        english_keywords = ["subject", "grade", "credit", "course", "score", "average"]

        french_count = sum(1 for kw in french_keywords if kw in all_text)
        english_count = sum(1 for kw in english_keywords if kw in all_text)

        if french_count > english_count:
            return "fr"
        return "en"

    def _determine_status(self, confidence: float) -> str:
        """Determine document status based on confidence and quality.

        Args:
            confidence: Overall confidence score

        Returns:
            Status string
        """
        # Check for unprocessable conditions
        for flag in self.quality_flags:
            if "low_dpi" in flag:
                return "unprocessable"

        # Check confidence thresholds
        if confidence >= settings.CONFIDENCE_HIGH_THRESHOLD:
            return "processing"  # Ready for matching
        elif confidence >= settings.CONFIDENCE_MEDIUM_THRESHOLD:
            return "needs_review"
        else:
            return "needs_review"

    def build_error_result(self, error: str) -> ExtractionResult:
        """Build an error result.

        Args:
            error: Error message

        Returns:
            ExtractionResult with error
        """
        return ExtractionResult(
            document_id=str(self.document_id),
            extracted_at=datetime.utcnow().isoformat(),
            page_count=0,
            pages=[],
            total_rows=0,
            overall_confidence=0.0,
            detected_language="unknown",
            quality_flags=self.quality_flags,
            status="failed",
            error=error,
        )
