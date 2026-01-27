"""OCR extraction using PaddleOCR PP-Structure.

Implements:
- Table detection with PP-Structure
- Cell-level OCR with bounding boxes
- Row reconstruction with subject/grade alignment
- Confidence scoring
"""

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from PIL import Image

from app.core.config import settings

logger = logging.getLogger(__name__)

# Lazy import PaddleOCR to avoid loading at module import time
_ocr_engine = None
_table_engine = None


def get_ocr_engine():
    """Get or create OCR engine (lazy loading)."""
    global _ocr_engine
    if _ocr_engine is None:
        from paddleocr import PaddleOCR

        _ocr_engine = PaddleOCR(
            use_angle_cls=settings.OCR_USE_ANGLE_CLS,
            lang="en",  # Use English as base, handles multilingual
            use_gpu=settings.OCR_USE_GPU,
            show_log=False,
        )
        logger.info("Initialized PaddleOCR engine")
    return _ocr_engine


def get_table_engine():
    """Get or create PP-Structure table engine (lazy loading)."""
    global _table_engine
    if _table_engine is None:
        from paddleocr import PPStructure

        _table_engine = PPStructure(
            table=True,
            ocr=True,
            show_log=False,
            use_gpu=settings.OCR_USE_GPU,
        )
        logger.info("Initialized PP-Structure engine")
    return _table_engine


@dataclass
class BoundingBox:
    """Bounding box coordinates."""

    x1: int
    y1: int
    x2: int
    y2: int

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {"x1": self.x1, "y1": self.y1, "x2": self.x2, "y2": self.y2}

    @classmethod
    def from_points(cls, points: list) -> "BoundingBox":
        """Create from list of corner points.

        Args:
            points: List of [x, y] coordinates

        Returns:
            BoundingBox
        """
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        return cls(
            x1=int(min(xs)),
            y1=int(min(ys)),
            x2=int(max(xs)),
            y2=int(max(ys)),
        )


@dataclass
class OCRCell:
    """Represents a single OCR cell extraction."""

    text: str
    confidence: float
    bbox: BoundingBox
    row_index: int = -1
    col_index: int = -1


@dataclass
class TableRow:
    """Represents a reconstructed table row."""

    row_index: int
    cells: list[OCRCell]
    raw_subject: str = ""
    raw_grade: str = ""
    subject_bbox: BoundingBox | None = None
    grade_bbox: BoundingBox | None = None
    subject_confidence: float = 0.0
    grade_confidence: float = 0.0

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "row_index": self.row_index,
            "raw_subject": self.raw_subject,
            "raw_grade": self.raw_grade,
            "subject_bbox": self.subject_bbox.to_dict() if self.subject_bbox else None,
            "grade_bbox": self.grade_bbox.to_dict() if self.grade_bbox else None,
            "subject_confidence": self.subject_confidence,
            "grade_confidence": self.grade_confidence,
        }


@dataclass
class TableExtractionResult:
    """Result of table extraction from a page."""

    page_number: int
    tables_found: int
    rows: list[TableRow]
    raw_text: str
    overall_confidence: float
    table_bbox: BoundingBox | None = None
    success: bool = True
    error: str | None = None


class OCRExtractor:
    """Extracts structured data from document images using PaddleOCR."""

    # Keywords that indicate a grades table
    TABLE_KEYWORDS = [
        "subject", "module", "course", "matière", "unité",
        "grade", "note", "mark", "score",
        "credit", "coefficient", "ects",
    ]

    # Patterns that look like grades
    GRADE_PATTERNS = [
        r"\d{1,2}[.,]\d{1,2}",  # Numeric like 15.5
        r"\d{1,2}/\d{2}",  # Fraction like 15/20
        r"[A-F][+-]?",  # Letter grades
    ]

    def __init__(self) -> None:
        """Initialize OCR extractor."""
        self.ocr = None
        self.table_engine = None

    def _ensure_engines(self) -> None:
        """Ensure OCR engines are loaded."""
        if self.ocr is None:
            self.ocr = get_ocr_engine()
        if self.table_engine is None:
            self.table_engine = get_table_engine()

    def extract_tables(
        self,
        image: Image.Image,
        page_number: int,
    ) -> TableExtractionResult:
        """Extract tables from a page image.

        Args:
            image: PIL Image
            page_number: Page number (1-indexed)

        Returns:
            TableExtractionResult
        """
        self._ensure_engines()

        try:
            # Convert to numpy array
            img_array = np.array(image)

            # Run PP-Structure for table detection
            result = self.table_engine(img_array)

            # Filter for table regions
            tables = [r for r in result if r.get("type") == "table"]

            if not tables:
                # Fall back to full-page OCR if no tables detected
                logger.info(f"No tables detected on page {page_number}, using full-page OCR")
                return self._extract_full_page(image, page_number)

            # Process the most relevant table (heuristic: largest or first with keywords)
            best_table = self._select_best_table(tables)
            rows = self._extract_table_rows(best_table, img_array)

            # Calculate overall confidence
            confidences = []
            for row in rows:
                if row.subject_confidence > 0:
                    confidences.append(row.subject_confidence)
                if row.grade_confidence > 0:
                    confidences.append(row.grade_confidence)

            overall_conf = sum(confidences) / len(confidences) if confidences else 0.0

            # Get raw text
            raw_text = self._get_raw_text(result)

            return TableExtractionResult(
                page_number=page_number,
                tables_found=len(tables),
                rows=rows,
                raw_text=raw_text,
                overall_confidence=overall_conf,
                success=True,
            )

        except Exception as e:
            logger.error(f"Table extraction failed on page {page_number}: {e}")
            return TableExtractionResult(
                page_number=page_number,
                tables_found=0,
                rows=[],
                raw_text="",
                overall_confidence=0.0,
                success=False,
                error=str(e),
            )

    def _extract_full_page(
        self,
        image: Image.Image,
        page_number: int,
    ) -> TableExtractionResult:
        """Extract text from full page when no tables detected.

        Args:
            image: PIL Image
            page_number: Page number

        Returns:
            TableExtractionResult
        """
        try:
            img_array = np.array(image)
            result = self.ocr.ocr(img_array, cls=True)

            if not result or not result[0]:
                return TableExtractionResult(
                    page_number=page_number,
                    tables_found=0,
                    rows=[],
                    raw_text="",
                    overall_confidence=0.0,
                    success=True,  # No text is valid result
                )

            # Extract cells
            cells = []
            raw_texts = []
            for line in result[0]:
                bbox_points, (text, confidence) = line
                bbox = BoundingBox.from_points(bbox_points)
                cells.append(OCRCell(
                    text=text,
                    confidence=confidence,
                    bbox=bbox,
                ))
                raw_texts.append(text)

            # Try to reconstruct rows based on y-coordinates
            rows = self._reconstruct_rows_from_cells(cells)
            raw_text = "\n".join(raw_texts)

            # Calculate confidence
            avg_conf = sum(c.confidence for c in cells) / len(cells) if cells else 0.0

            return TableExtractionResult(
                page_number=page_number,
                tables_found=0,
                rows=rows,
                raw_text=raw_text,
                overall_confidence=avg_conf,
                success=True,
            )

        except Exception as e:
            logger.error(f"Full page OCR failed: {e}")
            return TableExtractionResult(
                page_number=page_number,
                tables_found=0,
                rows=[],
                raw_text="",
                overall_confidence=0.0,
                success=False,
                error=str(e),
            )

    def _select_best_table(self, tables: list[dict]) -> dict:
        """Select the most relevant table for grade extraction.

        Args:
            tables: List of detected tables

        Returns:
            Best table dict
        """
        if len(tables) == 1:
            return tables[0]

        # Score tables by keywords and size
        scored = []
        for table in tables:
            score = 0
            text = str(table.get("res", "")).lower()

            # Score by keywords
            for keyword in self.TABLE_KEYWORDS:
                if keyword in text:
                    score += 10

            # Score by size (larger tables likely more important)
            if "bbox" in table:
                bbox = table["bbox"]
                area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
                score += area / 10000

            scored.append((score, table))

        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[0][1]

    def _extract_table_rows(
        self,
        table: dict,
        img_array: np.ndarray,
    ) -> list[TableRow]:
        """Extract rows from a detected table.

        Args:
            table: PP-Structure table result
            img_array: Original image array

        Returns:
            List of TableRow
        """
        rows = []

        # PP-Structure provides HTML and cell structure
        html_content = table.get("res", {}).get("html", "")
        cell_boxes = table.get("res", {}).get("cell_bbox", [])

        if not cell_boxes:
            return rows

        # Group cells by row (based on y-coordinate clustering)
        cells_by_row = self._cluster_cells_by_row(cell_boxes, table)

        for row_idx, row_cells in enumerate(cells_by_row):
            if len(row_cells) < 2:
                continue

            # Sort cells by x-coordinate
            row_cells.sort(key=lambda c: c.bbox.x1)

            # Identify subject and grade columns
            # Heuristic: first long text is subject, short text/number is grade
            subject_cell = None
            grade_cell = None

            for cell in row_cells:
                text = cell.text.strip()
                if not text:
                    continue

                # Check if it looks like a grade
                if self._looks_like_grade(text):
                    if grade_cell is None:
                        grade_cell = cell
                else:
                    # Probably subject (longer text)
                    if subject_cell is None or len(text) > len(subject_cell.text):
                        subject_cell = cell

            if subject_cell or grade_cell:
                rows.append(TableRow(
                    row_index=row_idx,
                    cells=row_cells,
                    raw_subject=subject_cell.text if subject_cell else "",
                    raw_grade=grade_cell.text if grade_cell else "",
                    subject_bbox=subject_cell.bbox if subject_cell else None,
                    grade_bbox=grade_cell.bbox if grade_cell else None,
                    subject_confidence=subject_cell.confidence if subject_cell else 0.0,
                    grade_confidence=grade_cell.confidence if grade_cell else 0.0,
                ))

        return rows

    def _cluster_cells_by_row(
        self,
        cell_boxes: list,
        table: dict,
    ) -> list[list[OCRCell]]:
        """Cluster cells into rows based on y-coordinates.

        Args:
            cell_boxes: List of cell bounding boxes
            table: Table dict with OCR results

        Returns:
            List of cell lists (one per row)
        """
        # This is a simplified implementation
        # Real implementation would use table structure from PP-Structure

        cells = []
        ocr_results = table.get("res", {}).get("rec_res", [])

        for i, bbox in enumerate(cell_boxes):
            if i < len(ocr_results):
                text, conf = ocr_results[i]
            else:
                text, conf = "", 0.0

            cells.append(OCRCell(
                text=text,
                confidence=conf,
                bbox=BoundingBox(
                    x1=int(bbox[0]),
                    y1=int(bbox[1]),
                    x2=int(bbox[2]),
                    y2=int(bbox[3]),
                ),
            ))

        # Sort by y-coordinate
        cells.sort(key=lambda c: c.bbox.y1)

        # Cluster by y-coordinate with tolerance
        rows = []
        current_row = []
        current_y = -1
        y_tolerance = 20

        for cell in cells:
            if current_y < 0 or abs(cell.bbox.y1 - current_y) < y_tolerance:
                current_row.append(cell)
                current_y = cell.bbox.y1
            else:
                if current_row:
                    rows.append(current_row)
                current_row = [cell]
                current_y = cell.bbox.y1

        if current_row:
            rows.append(current_row)

        return rows

    def _reconstruct_rows_from_cells(
        self,
        cells: list[OCRCell],
    ) -> list[TableRow]:
        """Reconstruct table rows from ungrouped cells.

        Args:
            cells: List of OCR cells

        Returns:
            List of TableRow
        """
        if not cells:
            return []

        # Sort by y-coordinate
        sorted_cells = sorted(cells, key=lambda c: c.bbox.y1)

        # Cluster by y with tolerance
        rows = []
        current_row_cells = []
        current_y = sorted_cells[0].bbox.y1
        y_tolerance = 30

        for cell in sorted_cells:
            if abs(cell.bbox.y1 - current_y) < y_tolerance:
                current_row_cells.append(cell)
            else:
                if current_row_cells:
                    rows.append(self._cells_to_row(len(rows), current_row_cells))
                current_row_cells = [cell]
                current_y = cell.bbox.y1

        if current_row_cells:
            rows.append(self._cells_to_row(len(rows), current_row_cells))

        return rows

    def _cells_to_row(self, row_idx: int, cells: list[OCRCell]) -> TableRow:
        """Convert cells to TableRow."""
        cells.sort(key=lambda c: c.bbox.x1)

        subject_cell = None
        grade_cell = None

        for cell in cells:
            if self._looks_like_grade(cell.text):
                grade_cell = cell
            elif len(cell.text) > 3:
                subject_cell = cell

        return TableRow(
            row_index=row_idx,
            cells=cells,
            raw_subject=subject_cell.text if subject_cell else "",
            raw_grade=grade_cell.text if grade_cell else "",
            subject_bbox=subject_cell.bbox if subject_cell else None,
            grade_bbox=grade_cell.bbox if grade_cell else None,
            subject_confidence=subject_cell.confidence if subject_cell else 0.0,
            grade_confidence=grade_cell.confidence if grade_cell else 0.0,
        )

    def _looks_like_grade(self, text: str) -> bool:
        """Check if text looks like a grade value.

        Args:
            text: Text to check

        Returns:
            True if likely a grade
        """
        import re

        text = text.strip()

        # Short text that's numeric
        if len(text) <= 5:
            # Matches patterns like: 15, 15.5, 15/20, A, B+, etc.
            if re.match(r"^\d{1,2}([.,/]\d{1,2})?$", text):
                return True
            if re.match(r"^[A-Fa-f][+-]?$", text):
                return True

        return False

    def _get_raw_text(self, result: list) -> str:
        """Extract raw text from PP-Structure result.

        Args:
            result: PP-Structure result list

        Returns:
            Combined raw text
        """
        texts = []
        for item in result:
            if "res" in item:
                res = item["res"]
                if isinstance(res, list):
                    for r in res:
                        if isinstance(r, dict) and "text" in r:
                            texts.append(r["text"])
                        elif isinstance(r, (list, tuple)) and len(r) >= 2:
                            texts.append(str(r[1]))
        return "\n".join(texts)
