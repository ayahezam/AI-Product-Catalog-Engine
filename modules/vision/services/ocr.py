"""
Refactored OCR Pipeline.

Main orchestration layer for robust OCR processing.
Combines:
- Image preprocessing (auto-rotate, deskew, denoise, contrast)
- Multiple OCR engines with automatic fallback
- Retry logic with exponential backoff
- Quality assessment and confidence scoring
- Comprehensive logging

This module is the public API for OCR operations.
"""

import io
import logging
import time
from typing import Optional, Tuple

from modules.vision.services.ocr_engine import OCREngineFactory
from modules.vision.services.preprocessing import (
    assess_image_quality,
    preprocess_adaptive,
    preprocess_custom,
)

logger = logging.getLogger(__name__)


class OCRPipeline:
    """
    Main OCR pipeline orchestrator.
    Handles preprocessing, retry logic, fallback engines, and quality assessment.
    """

    def __init__(self, max_retries: int = 1, enable_preprocessing: bool = False, fast_mode: bool = True):
        """
        Initialize OCR pipeline.

        Args:
            max_retries: Max retry attempts per extraction (default: 1 for fast mode)
            enable_preprocessing: Enable adaptive image preprocessing (default: False)
            fast_mode: Skip quality assessment & heavy preprocessing (default: True)
        """
        self.max_retries = max_retries
        self.enable_preprocessing = enable_preprocessing
        self.fast_mode = fast_mode
        self.engine_factory = OCREngineFactory()
        logger.info(
            "OCRPipeline initialized. Fast: %s, Retries: %d, Preprocessing: %s",
            fast_mode,
            max_retries,
            enable_preprocessing,
        )

    def extract_text(
        self,
        image_bytes: bytes,
        filename: str = "image.jpg",
        min_confidence: float = 0.3,
    ) -> dict:
        """
        Main extraction method with full pipeline.

        Args:
            image_bytes: Raw image bytes
            filename: Original filename for logging
            min_confidence: Minimum acceptable confidence (0.0-1.0)

        Returns:
            dict with keys:
                - text: Extracted text
                - confidence: Confidence score (0.0-1.0)
                - engine: Which OCR engine was used
                - preprocessing_applied: List of preprocessing steps
                - quality_metrics: Image quality assessment (or None if fast_mode)
                - attempt_number: Which attempt succeeded
                - warnings: List of warning messages
                - metadata: Engine-specific metadata

        Raises:
            RuntimeError if all extraction attempts fail
        """
        warnings = []
        attempt = 0
        quality_metrics = None

        # Stage 1: Quality Assessment (skip in fast mode)
        if not self.fast_mode:
            logger.info("[%s] Stage 1: Quality Assessment", filename)
            quality_metrics = assess_image_quality(image_bytes)
            if quality_metrics.quality_rating == "poor":
                msg = f"Poor image quality detected. OCR results may be inaccurate."
                logger.warning(msg)
                warnings.append(msg)

        # Retry loop - minimal backoff in fast mode
        backoff_times = [0.5, 1.0, 2.0, 4.0]

        for attempt in range(self.max_retries):
            try:
                # Stage 2: Preprocessing (skip in fast mode unless needed)
                if self.enable_preprocessing and not self.fast_mode:
                    logger.info("[%s] Stage 2: Preprocessing", filename)
                    preprocessed, preproc_metadata = preprocess_adaptive(image_bytes)
                else:
                    preprocessed = image_bytes
                    preproc_metadata = {"steps_applied": []}

                # Stage 3: OCR with Engine Fallback
                logger.info("[%s] OCR extraction (attempt %d/%d)", filename, attempt + 1, self.max_retries)
                text, confidence, engine_name, engine_metadata = (
                    self.engine_factory.extract_text_with_fallback(
                        preprocessed,
                        filename=filename,
                        min_confidence=min_confidence,
                    )
                )

                logger.info(
                    "[%s] ✓ Success with %s (confidence: %.0f%%)",
                    filename,
                    engine_name,
                    confidence * 100,
                )

                # Success - return result
                return {
                    "text": text,
                    "confidence": round(confidence, 2),
                    "engine": engine_name,
                    "preprocessing_applied": preproc_metadata.get("steps_applied", []),
                    "quality_metrics": {
                        "rating": quality_metrics.quality_rating if quality_metrics else "unknown",
                        "blur_score": quality_metrics.blur_score if quality_metrics else None,
                        "brightness": quality_metrics.brightness if quality_metrics else None,
                        "contrast": quality_metrics.contrast if quality_metrics else None,
                        "resolution": quality_metrics.resolution if quality_metrics else None,
                    } if quality_metrics else None,
                    "attempt_number": attempt + 1,
                    "warnings": warnings,
                    "metadata": engine_metadata,
                }

            except Exception as exc:
                logger.warning("[%s] Attempt %d failed: %s", filename, attempt + 1, exc)
                warnings.append(f"Attempt {attempt + 1}: {exc}")

                # Apply exponential backoff before retry (skip in fast mode on first try)
                if attempt < self.max_retries - 1 and not (self.fast_mode and attempt == 0):
                    backoff = backoff_times[min(attempt, len(backoff_times) - 1)]
                    logger.info("[%s] Waiting %.1f seconds before retry...", filename, backoff)
                    time.sleep(backoff)

        # All attempts exhausted
        error_msg = f"OCR extraction failed after {self.max_retries} attempts for {filename}"
        logger.error(error_msg)
        raise RuntimeError(error_msg)

    def extract_text_batch(
        self,
        image_bytes_list: list[bytes],
        filenames: Optional[list[str]] = None,
        min_confidence: float = 0.3,
    ) -> list[dict]:
        """
        Batch extraction for multiple images.

        Args:
            image_bytes_list: List of image byte objects
            filenames: Optional list of filenames for logging
            min_confidence: Minimum acceptable confidence

        Returns:
            List of extraction results (one dict per image)
        """
        if not filenames:
            filenames = [f"image_{i}.jpg" for i in range(len(image_bytes_list))]

        results = []
        for idx, (img_bytes, filename) in enumerate(zip(image_bytes_list, filenames)):
            logger.info(
                "Batch extraction: %d/%d - %s",
                idx + 1,
                len(image_bytes_list),
                filename,
            )
            try:
                result = self.extract_text(img_bytes, filename, min_confidence)
                results.append(result)
            except RuntimeError as exc:
                logger.error("Batch extraction failed for %s: %s", filename, exc)
                results.append({
                    "text": "",
                    "confidence": 0.0,
                    "engine": "FAILED",
                    "attempt_number": self.max_retries,
                    "warnings": [str(exc)],
                    "metadata": {},
                    "error": str(exc),
                })

        logger.info("Batch extraction complete. Successful: %d/%d", 
                   sum(1 for r in results if r["confidence"] > 0), 
                   len(results))
        return results

    def extract_text_with_custom_preprocessing(
        self,
        image_bytes: bytes,
        filename: str = "image.jpg",
        min_confidence: float = 0.3,
        # Custom preprocessing options
        do_rotate: bool = True,
        do_deskew: bool = True,
        do_denoise: bool = True,
        do_enhance_contrast: bool = True,
        do_grayscale: bool = False,
    ) -> dict:
        """
        Extract text with custom preprocessing configuration.

        Args:
            image_bytes: Raw image bytes
            filename: Original filename
            min_confidence: Minimum acceptable confidence
            do_rotate, do_deskew, etc.: Preprocessing options

        Returns:
            Extraction result dict (same as extract_text)
        """
        warnings = []
        logger.info("[%s] Custom preprocessing extraction", filename)

        try:
            # Custom preprocessing
            preprocessed, preproc_metadata = preprocess_custom(
                image_bytes,
                do_rotate=do_rotate,
                do_deskew=do_deskew,
                do_denoise=do_denoise,
                do_enhance_contrast=do_enhance_contrast,
                do_grayscale=do_grayscale,
            )

            # OCR with fallback
            text, confidence, engine_name, engine_metadata = (
                self.engine_factory.extract_text_with_fallback(
                    preprocessed,
                    filename=filename,
                    min_confidence=min_confidence,
                )
            )

            return {
                "text": text,
                "confidence": round(confidence, 2),
                "engine": engine_name,
                "preprocessing_applied": preproc_metadata.get("steps_applied", []),
                "attempt_number": 1,
                "warnings": warnings,
                "metadata": engine_metadata,
            }

        except Exception as exc:
            logger.error("[%s] Custom extraction failed: %s", filename, exc)
            raise

    # ── High-level convenience methods ─────────────────────────────────────────

    def extract_from_file(self, filepath: str, min_confidence: float = 0.3) -> dict:
        """
        Extract text from a local image file.

        Args:
            filepath: Path to image file
            min_confidence: Minimum acceptable confidence

        Returns:
            Extraction result dict
        """
        try:
            with open(filepath, "rb") as f:
                image_bytes = f.read()
            return self.extract_text(image_bytes, filename=filepath, min_confidence=min_confidence)
        except Exception as exc:
            logger.error("Failed to extract from file %s: %s", filepath, exc)
            raise

    def extract_from_url(self, url: str, min_confidence: float = 0.3) -> dict:
        """
        Extract text from remote image URL.

        Args:
            url: Image URL
            min_confidence: Minimum acceptable confidence

        Returns:
            Extraction result dict
        """
        try:
            import requests
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            image_bytes = response.content
            return self.extract_text(image_bytes, filename=url, min_confidence=min_confidence)
        except Exception as exc:
            logger.error("Failed to extract from URL %s: %s", url, exc)
            raise


# ═══════════════════════════════════════════════════════════════════════════════
# Module-level convenience functions (for backward compatibility)
# ═══════════════════════════════════════════════════════════════════════════════

# Global pipeline instance (lazy-loaded)
_PIPELINE: Optional[OCRPipeline] = None


def _get_pipeline() -> OCRPipeline:
    """Get or create global OCR pipeline instance with optimized settings."""
    global _PIPELINE
    if _PIPELINE is None:
        # Fast mode: 1 retry, no preprocessing, skip quality assessment
        _PIPELINE = OCRPipeline(max_retries=1, enable_preprocessing=False, fast_mode=True)
    return _PIPELINE


def extract_text(image_bytes: bytes, filename: str = "image.jpg") -> str:
    """
    Simple extraction function (backward compatible with old API).
    Uses global pipeline instance.

    Args:
        image_bytes: Raw image bytes
        filename: Original filename

    Returns:
        Extracted text string

    Raises:
        RuntimeError if extraction fails
    """
    pipeline = _get_pipeline()
    result = pipeline.extract_text(image_bytes, filename, min_confidence=0.3)
    return result["text"]


def extract_text_detailed(image_bytes: bytes, filename: str = "image.jpg") -> dict:
    """
    Extract text with detailed metadata (recommended).

    Args:
        image_bytes: Raw image bytes
        filename: Original filename

    Returns:
        Full result dict with confidence, engine, warnings, etc.
    """
    pipeline = _get_pipeline()
    return pipeline.extract_text(image_bytes, filename, min_confidence=0.3)