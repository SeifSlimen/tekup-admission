"""Image preprocessing with OpenCV.

Implements:
- Deskewing
- Denoising  
- Binarization
- Contrast normalization
- Quality checks (DPI, blur detection)
"""

import io
import logging
from dataclasses import dataclass
from enum import Enum

import cv2
import numpy as np
from PIL import Image

from app.core.config import settings

logger = logging.getLogger(__name__)


class QualityIssue(str, Enum):
    """Types of quality issues detected."""

    LOW_DPI = "low_dpi"
    BLURRY = "blurry"
    HANDWRITTEN = "handwritten"
    LOW_CONTRAST = "low_contrast"
    SKEWED = "skewed"


@dataclass
class QualityCheckResult:
    """Result of image quality assessment."""

    passed: bool
    estimated_dpi: int
    blur_score: float
    contrast_score: float
    skew_angle: float
    issues: list[QualityIssue]
    is_processable: bool  # False means UNPROCESSABLE status


class ImagePreprocessor:
    """Preprocesses images for optimal OCR results."""

    def __init__(
        self,
        min_dpi: int = 150,
        blur_threshold: float = 100.0,
        target_dpi: int = 300,
    ) -> None:
        """Initialize preprocessor.

        Args:
            min_dpi: Minimum acceptable DPI
            blur_threshold: Variance of Laplacian threshold for blur
            target_dpi: Target DPI for scaling
        """
        self.min_dpi = min_dpi
        self.blur_threshold = blur_threshold
        self.target_dpi = target_dpi

    def check_quality(
        self,
        image: Image.Image,
        stated_dpi: int = 72,
    ) -> QualityCheckResult:
        """Check image quality for OCR suitability.

        Args:
            image: PIL Image
            stated_dpi: DPI from metadata

        Returns:
            QualityCheckResult
        """
        # Convert to numpy array
        img_array = np.array(image)
        if len(img_array.shape) == 3:
            gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        else:
            gray = img_array

        issues = []

        # Estimate DPI (use stated DPI, but check if reasonable)
        estimated_dpi = self._estimate_dpi(image, stated_dpi)
        if estimated_dpi < self.min_dpi:
            issues.append(QualityIssue.LOW_DPI)

        # Check blur using variance of Laplacian
        blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
        if blur_score < self.blur_threshold:
            issues.append(QualityIssue.BLURRY)

        # Check contrast
        contrast_score = gray.std()
        if contrast_score < 30:
            issues.append(QualityIssue.LOW_CONTRAST)

        # Detect skew
        skew_angle = self._detect_skew(gray)
        if abs(skew_angle) > 5:
            issues.append(QualityIssue.SKEWED)

        # Determine if processable
        # Low DPI is a hard failure per Section 12.1
        is_processable = QualityIssue.LOW_DPI not in issues
        passed = len(issues) == 0

        return QualityCheckResult(
            passed=passed,
            estimated_dpi=estimated_dpi,
            blur_score=blur_score,
            contrast_score=contrast_score,
            skew_angle=skew_angle,
            issues=issues,
            is_processable=is_processable,
        )

    def preprocess(
        self,
        image: Image.Image,
        deskew: bool = True,
        denoise: bool = True,
        binarize: bool = False,
        enhance_contrast: bool = True,
    ) -> Image.Image:
        """Apply preprocessing pipeline to image.

        Args:
            image: Input PIL Image
            deskew: Whether to correct rotation
            denoise: Whether to apply noise reduction
            binarize: Whether to convert to binary
            enhance_contrast: Whether to enhance contrast

        Returns:
            Preprocessed PIL Image
        """
        # Convert to numpy
        img_array = np.array(image)

        # Convert to grayscale for processing
        if len(img_array.shape) == 3:
            gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        else:
            gray = img_array.copy()

        # 1. Deskew
        if deskew:
            angle = self._detect_skew(gray)
            if abs(angle) > 0.5:
                gray = self._rotate_image(gray, angle)
                logger.debug(f"Deskewed by {angle:.2f} degrees")

        # 2. Denoise
        if denoise:
            gray = cv2.fastNlMeansDenoising(gray, None, h=10, templateWindowSize=7, searchWindowSize=21)

        # 3. Enhance contrast
        if enhance_contrast:
            gray = self._enhance_contrast(gray)

        # 4. Binarize (optional - sometimes helps OCR)
        if binarize:
            gray = cv2.adaptiveThreshold(
                gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
            )

        # Convert back to PIL Image (RGB for consistency)
        processed = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
        return Image.fromarray(processed)

    def _detect_skew(self, gray: np.ndarray) -> float:
        """Detect skew angle using Hough transform.

        Args:
            gray: Grayscale image array

        Returns:
            Skew angle in degrees
        """
        try:
            # Edge detection
            edges = cv2.Canny(gray, 50, 150, apertureSize=3)

            # Hough line detection
            lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=100)

            if lines is None or len(lines) == 0:
                return 0.0

            # Calculate angles
            angles = []
            for line in lines[:50]:  # Limit to first 50 lines
                rho, theta = line[0]
                angle = (theta * 180 / np.pi) - 90
                if -45 < angle < 45:
                    angles.append(angle)

            if not angles:
                return 0.0

            # Return median angle
            return float(np.median(angles))

        except Exception as e:
            logger.warning(f"Skew detection failed: {e}")
            return 0.0

    def _rotate_image(self, img: np.ndarray, angle: float) -> np.ndarray:
        """Rotate image by given angle.

        Args:
            img: Image array
            angle: Rotation angle in degrees

        Returns:
            Rotated image
        """
        h, w = img.shape[:2]
        center = (w // 2, h // 2)
        rotation_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)

        # Calculate new bounding box size
        cos = np.abs(rotation_matrix[0, 0])
        sin = np.abs(rotation_matrix[0, 1])
        new_w = int((h * sin) + (w * cos))
        new_h = int((h * cos) + (w * sin))

        # Adjust rotation matrix
        rotation_matrix[0, 2] += (new_w / 2) - center[0]
        rotation_matrix[1, 2] += (new_h / 2) - center[1]

        return cv2.warpAffine(img, rotation_matrix, (new_w, new_h), flags=cv2.INTER_LINEAR, borderValue=255)

    def _enhance_contrast(self, gray: np.ndarray) -> np.ndarray:
        """Enhance contrast using CLAHE.

        Args:
            gray: Grayscale image

        Returns:
            Contrast-enhanced image
        """
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        return clahe.apply(gray)

    def _estimate_dpi(self, image: Image.Image, stated_dpi: int) -> int:
        """Estimate effective DPI.

        Args:
            image: PIL Image
            stated_dpi: DPI from metadata

        Returns:
            Estimated DPI
        """
        # Use stated DPI if reasonable
        if 72 <= stated_dpi <= 600:
            return stated_dpi

        # Heuristic: assume A4/Letter size and estimate from dimensions
        # A4 at 300 DPI = 2480 x 3508 pixels
        # Letter at 300 DPI = 2550 x 3300 pixels
        w, h = image.width, image.height
        max_dim = max(w, h)

        # Rough estimation
        if max_dim > 3000:
            return 300
        elif max_dim > 2000:
            return 200
        elif max_dim > 1500:
            return 150
        else:
            return 72

    def image_to_bytes(self, image: Image.Image) -> bytes:
        """Convert PIL Image to bytes.

        Args:
            image: PIL Image

        Returns:
            PNG bytes
        """
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()
