"""Document normalization: PDF to images, format standardization.

Converts input documents to a consistent format for OCR processing.
"""

import io
import logging
from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from pdf2image import convert_from_bytes
from pdf2image.exceptions import PDFPageCountError, PDFSyntaxError

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class NormalizedPage:
    """Represents a normalized page ready for processing."""

    page_number: int
    image: Image.Image
    width: int
    height: int
    dpi: int
    format: str = "PNG"


@dataclass
class NormalizationResult:
    """Result of document normalization."""

    pages: list[NormalizedPage]
    page_count: int
    original_format: str
    success: bool
    error: str | None = None


class DocumentNormalizer:
    """Normalizes documents to consistent image format for OCR."""

    SUPPORTED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/jpg", "image/tiff"}
    PDF_TYPE = "application/pdf"

    def __init__(self, target_dpi: int = 300) -> None:
        """Initialize normalizer.

        Args:
            target_dpi: Target DPI for PDF conversion (default: 300)
        """
        self.target_dpi = target_dpi

    def normalize(
        self,
        data: bytes,
        content_type: str,
    ) -> NormalizationResult:
        """Normalize a document to page images.

        Args:
            data: Raw document bytes
            content_type: MIME type

        Returns:
            NormalizationResult with list of page images
        """
        try:
            if content_type == self.PDF_TYPE:
                return self._normalize_pdf(data)
            elif content_type in self.SUPPORTED_IMAGE_TYPES:
                return self._normalize_image(data, content_type)
            else:
                return NormalizationResult(
                    pages=[],
                    page_count=0,
                    original_format=content_type,
                    success=False,
                    error=f"Unsupported content type: {content_type}",
                )
        except Exception as e:
            logger.error(f"Normalization failed: {e}")
            return NormalizationResult(
                pages=[],
                page_count=0,
                original_format=content_type,
                success=False,
                error=str(e),
            )

    def _normalize_pdf(self, data: bytes) -> NormalizationResult:
        """Convert PDF to images.

        Args:
            data: PDF bytes

        Returns:
            NormalizationResult
        """
        try:
            # Convert PDF pages to images at target DPI
            images = convert_from_bytes(
                data,
                dpi=self.target_dpi,
                fmt="PNG",
            )

            pages = []
            for i, img in enumerate(images, start=1):
                # Convert to RGB if necessary
                if img.mode != "RGB":
                    img = img.convert("RGB")

                pages.append(NormalizedPage(
                    page_number=i,
                    image=img,
                    width=img.width,
                    height=img.height,
                    dpi=self.target_dpi,
                ))

            logger.info(f"Normalized PDF: {len(pages)} pages at {self.target_dpi} DPI")
            return NormalizationResult(
                pages=pages,
                page_count=len(pages),
                original_format="PDF",
                success=True,
            )

        except PDFPageCountError as e:
            logger.error(f"PDF page count error: {e}")
            return NormalizationResult(
                pages=[],
                page_count=0,
                original_format="PDF",
                success=False,
                error=f"Invalid PDF: {e}",
            )
        except PDFSyntaxError as e:
            logger.error(f"PDF syntax error: {e}")
            return NormalizationResult(
                pages=[],
                page_count=0,
                original_format="PDF",
                success=False,
                error=f"Corrupted PDF: {e}",
            )

    def _normalize_image(
        self,
        data: bytes,
        content_type: str,
    ) -> NormalizationResult:
        """Normalize a single image.

        Args:
            data: Image bytes
            content_type: MIME type

        Returns:
            NormalizationResult
        """
        try:
            img = Image.open(io.BytesIO(data))

            # Convert to RGB
            if img.mode != "RGB":
                img = img.convert("RGB")

            # Try to get DPI from image metadata
            dpi = self._get_image_dpi(img)

            page = NormalizedPage(
                page_number=1,
                image=img,
                width=img.width,
                height=img.height,
                dpi=dpi,
            )

            logger.info(f"Normalized image: {img.width}x{img.height} at {dpi} DPI")
            return NormalizationResult(
                pages=[page],
                page_count=1,
                original_format=content_type,
                success=True,
            )

        except Exception as e:
            logger.error(f"Image normalization failed: {e}")
            return NormalizationResult(
                pages=[],
                page_count=0,
                original_format=content_type,
                success=False,
                error=str(e),
            )

    def _get_image_dpi(self, img: Image.Image) -> int:
        """Extract DPI from image metadata.

        Args:
            img: PIL Image

        Returns:
            DPI (defaults to 72 if not available)
        """
        try:
            dpi_info = img.info.get("dpi")
            if dpi_info:
                # DPI can be a tuple (x, y) or single value
                if isinstance(dpi_info, tuple):
                    return int(dpi_info[0])
                return int(dpi_info)
        except Exception:
            pass

        # Default assumption for images without DPI info
        return 72

    def image_to_bytes(self, img: Image.Image, format: str = "PNG") -> bytes:
        """Convert PIL Image to bytes.

        Args:
            img: PIL Image
            format: Output format

        Returns:
            Image bytes
        """
        buffer = io.BytesIO()
        img.save(buffer, format=format)
        return buffer.getvalue()
