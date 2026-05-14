"""
OCR Engine Abstraction Layer.

Provides a common interface for multiple OCR engines:
- OCRSpace (cloud-based, best quality)
- Tesseract (local, fast)
- PaddleOCR (multilingual, fallback)

Design: Abstract base class + concrete implementations for easy swapping.
"""

import io
import json
import logging
import os
import time
from abc import ABC, abstractmethod
from typing import Optional, Tuple

import requests

try:
    import pytesseract
    from PIL import Image as PILImage
    _TESSERACT_AVAILABLE = True
except ImportError:
    _TESSERACT_AVAILABLE = False

try:
    from paddleocr import PaddleOCR
    _PADDLEOCR_AVAILABLE = True
except ImportError:
    _PADDLEOCR_AVAILABLE = False

logger = logging.getLogger(__name__)


class OCREngine(ABC):
    """
    Abstract base class for OCR engines.
    All OCR implementations must inherit from this.
    """

    @abstractmethod
    def extract_text(self, image_bytes: bytes, filename: str = "image.jpg") -> Tuple[str, float, dict]:
        """
        Extract text from image bytes.

        Args:
            image_bytes: Raw image data (bytes)
            filename: Original filename for logging

        Returns:
            Tuple of (extracted_text, confidence_score, metadata_dict)
            - extracted_text: Plain text string
            - confidence_score: 0.0-1.0 estimate of OCR accuracy
            - metadata_dict: Engine-specific metadata (e.g., API errors, processing details)
        """
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if OCR engine is available (dependencies installed, APIs configured)."""
        pass

    @abstractmethod
    def name(self) -> str:
        """Human-readable engine name."""
        pass


# ═══════════════════════════════════════════════════════════════════════════════
# OCRSpace Implementation (Cloud-based, primary)
# ═══════════════════════════════════════════════════════════════════════════════


class OCRSpaceEngine(OCREngine):
    """
    OCRSpace cloud-based OCR engine.
    - Reliable and high-quality
    - Requires API key
    - Supports Engine 1 and Engine 2
    """

    API_URL = "https://api.ocr.space/parse/image"

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize OCRSpace engine.

        Args:
            api_key: OCR.space API key. If None, reads from OCR_API_KEY env var.
        """
        self.api_key = api_key or os.environ.get("OCR_API_KEY", "").strip()

    def is_available(self) -> bool:
        """Check if API key is configured."""
        return bool(self.api_key)

    def name(self) -> str:
        return "OCRSpace"

    def extract_text(self, image_bytes: bytes, filename: str = "image.jpg") -> Tuple[str, float, dict]:
        """
        Extract text via OCRSpace API.
        Tries Engine 2 first (better for special chars), falls back to Engine 1.
        """
        if not self.is_available():
            raise ValueError("OCR_API_KEY not configured")

        metadata = {"engine": 2, "attempts": 0}

        for engine_version in [2, 1]:
            metadata["engine"] = engine_version
            metadata["attempts"] += 1

            try:
                result = self._call_api(image_bytes, filename, engine_version)
                if result["text"]:
                    metadata["success"] = True
                    return result["text"], result["confidence"], metadata
                else:
                    metadata["last_error"] = "Empty response from OCRSpace"
            except Exception as exc:
                metadata["last_error"] = str(exc)
                logger.warning(
                    "[%s] Engine %d failed: %s",
                    self.name(),
                    engine_version,
                    exc,
                )

        raise RuntimeError(
            f"OCRSpace extraction failed. Last error: {metadata.get('last_error', 'unknown')}"
        )

    def _call_api(self, image_bytes: bytes, filename: str, engine: int) -> dict:
        """
        Call OCRSpace API and parse response.

        Returns:
            dict with keys: text, confidence, error
        """
        payload = {
            "apikey": self.api_key,
            "language": "eng",
            "isOverlayRequired": True,
            "OCREngine": engine,
        }
        files = {"file": (filename, io.BytesIO(image_bytes), "image/jpeg")}

        logger.debug("[%s] Calling API with engine %d", self.name(), engine)
        response = requests.post(self.API_URL, data=payload, files=files, timeout=30)

        if response.status_code != 200:
            raise RuntimeError(
                f"OCRSpace HTTP {response.status_code}: {response.text}"
            )

        result = response.json()

        if result.get("IsErroredOnProcessing"):
            raise RuntimeError(
                f"OCRSpace processing error: {result.get('ErrorMessage')}"
            )

        text = self._build_text_from_overlay(result)
        # Estimate confidence: if we got text, assume high confidence
        confidence = 0.90 if text else 0.0

        return {
            "text": text,
            "confidence": confidence,
            "error": None,
        }

    @staticmethod
    def _build_text_from_overlay(result: dict) -> str:
        """
        Reconstruct text from OCRSpace overlay (preserves reading order).
        Falls back to plain parsed text if no overlay.
        """
        parsed_results = result.get("ParsedResults", [])
        if not parsed_results:
            return ""

        lines_out = []

        for page in parsed_results:
            exit_code = page.get("FileParseExitCode")
            if exit_code != 1:
                logger.warning("Page parse error (code %d): %s", exit_code, page.get("ErrorMessage"))
                continue

            overlay = page.get("TextOverlay")

            if overlay and overlay.get("HasOverlay"):
                # Use overlay for precise line-by-line reconstruction
                for line in overlay.get("Lines", []):
                    words = sorted(line.get("Words", []), key=lambda w: w["Left"])
                    sentence = " ".join(w["WordText"] for w in words)
                    lines_out.append(sentence)
            else:
                # Fallback to plain text
                parsed_text = page.get("ParsedText", "").strip()
                if parsed_text:
                    lines_out.append(parsed_text)

        return "\n".join(lines_out)


# ═══════════════════════════════════════════════════════════════════════════════
# Tesseract Implementation (Local)
# ═══════════════════════════════════════════════════════════════════════════════


class TesseractEngine(OCREngine):
    """
    Tesseract local OCR engine.
    - No API key required (local processing)
    - Fast for simple documents
    - Limited multilingual support (but still good for European languages)
    - Requires system-level Tesseract installation
    """

    def __init__(self, lang: str = "eng"):
        """
        Initialize Tesseract engine.

        Args:
            lang: Language code(s) for Tesseract (e.g., 'eng', 'fra+deu', 'fra')
        """
        self.lang = lang

    def is_available(self) -> bool:
        """Check if Tesseract is installed and accessible."""
        if not _TESSERACT_AVAILABLE:
            return False
        try:
            pytesseract.get_tesseract_version()
            return True
        except Exception:
            return False

    def name(self) -> str:
        return f"Tesseract ({self.lang})"

    def extract_text(self, image_bytes: bytes, filename: str = "image.jpg") -> Tuple[str, float, dict]:
        """Extract text via local Tesseract."""
        if not self.is_available():
            raise RuntimeError("Tesseract not installed or not found in PATH")

        try:
            img = PILImage.open(io.BytesIO(image_bytes))
            logger.debug("[%s] Starting extraction for %s", self.name(), filename)

            # Extract text with confidence config
            data = pytesseract.image_to_data(
                img,
                lang=self.lang,
                output_type=pytesseract.Output.DICT,
            )

            # Build text from data
            text_lines = []
            for line_idx in range(len(data["text"])):
                if data["text"][line_idx].strip():
                    text_lines.append(data["text"][line_idx])

            text = "\n".join(text_lines)

            # Calculate average confidence from detected words
            confidences = [
                int(conf)
                for conf in data["conf"]
                if int(conf) > 0  # -1 = rejected text
            ]
            confidence = sum(confidences) / len(confidences) / 100.0 if confidences else 0.5

            metadata = {
                "words_detected": len([t for t in data["text"] if t.strip()]),
                "confidence_avg": round(confidence, 2),
            }

            return text, confidence, metadata

        except Exception as exc:
            raise RuntimeError(f"Tesseract extraction failed: {exc}")


# ═══════════════════════════════════════════════════════════════════════════════
# PaddleOCR Implementation (Multilingual Fallback)
# ═══════════════════════════════════════════════════════════════════════════════


class PaddleOCREngine(OCREngine):
    """
    PaddleOCR multilingual OCR engine (from Baidu).
    - Excellent multilingual support (100+ languages)
    - Runs locally (no API calls)
    - Good for Latin-based languages + Arabic, Chinese, etc.
    - Large model (~100-200 MB download)
    - Good fallback for OCRSpace
    """

    def __init__(self, lang: str = "en"):
        """
        Initialize PaddleOCR engine.

        Args:
            lang: Language code (e.g., 'en', 'fr', 'ar', 'ch_sim', 'ch_tra')
                  See PaddleOCR docs for full list
        """
        self.lang = lang
        self._model = None

    def is_available(self) -> bool:
        """Check if PaddleOCR is installed."""
        if not _PADDLEOCR_AVAILABLE:
            logger.debug("PaddleOCR not installed")
            return False
        return True

    def name(self) -> str:
        return f"PaddleOCR ({self.lang})"

    def _get_model(self) -> "PaddleOCR":
        """Lazy-load PaddleOCR model (heavy, so we cache it)."""
        if self._model is None:
            logger.info("[%s] Loading model (first use)...", self.name())
            self._model = PaddleOCR(
                use_angle_cls=True,  # Detect text rotation
                lang=self.lang,
                use_gpu=False,  # Set to True if CUDA available
            )
        return self._model

    def extract_text(self, image_bytes: bytes, filename: str = "image.jpg") -> Tuple[str, float, dict]:
        """Extract text via PaddleOCR."""
        if not self.is_available():
            raise RuntimeError("PaddleOCR not installed")

        try:
            # Convert bytes to PIL Image
            img = PILImage.open(io.BytesIO(image_bytes))
            img_array = list(img.getdata())

            logger.debug("[%s] Starting extraction for %s", self.name(), filename)

            model = self._get_model()
            results = model.ocr(img_array, cls=True)

            # Parse results into text and confidence
            text_lines = []
            confidences = []

            if results:
                for line in results:
                    for word_data in line:
                        text, conf = word_data[1], word_data[2]
                        text_lines.append(text)
                        confidences.append(conf)

            text = " ".join(text_lines)
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0.5

            metadata = {
                "words_detected": len(text_lines),
                "confidence_avg": round(avg_confidence, 2),
            }

            return text, avg_confidence, metadata

        except Exception as exc:
            raise RuntimeError(f"PaddleOCR extraction failed: {exc}")


# ═══════════════════════════════════════════════════════════════════════════════
# OCR Engine Factory
# ═══════════════════════════════════════════════════════════════════════════════


class OCREngineFactory:
    """
    Factory for creating and managing OCR engines with fallback strategy.
    """

    def __init__(self):
        """Initialize factory with all available engines."""
        self.engines = [
            OCRSpaceEngine(),   # Primary (most accurate)
            TesseractEngine(),  # Secondary (fast fallback)
            PaddleOCREngine(),  # Tertiary (multilingual fallback)
        ]
        logger.info(
            "OCR Engine Factory initialized. Available: %s",
            [e.name() for e in self.engines if e.is_available()],
        )

    def get_available_engines(self) -> list[OCREngine]:
        """Return list of available OCR engines."""
        available = [e for e in self.engines if e.is_available()]
        if not available:
            raise RuntimeError("No OCR engines available")
        return available

    def extract_text_with_fallback(
        self,
        image_bytes: bytes,
        filename: str = "image.jpg",
        min_confidence: float = 0.3,
    ) -> Tuple[str, float, str, dict]:
        """
        Try extraction with available engines in priority order.
        Falls back to next engine if:
        1. Current engine fails (exception)
        2. Current engine returns empty text
        3. Current engine returns low confidence

        Returns:
            Tuple of (text, confidence, engine_name, metadata)
        """
        available_engines = self.get_available_engines()

        for engine in available_engines:
            try:
                logger.info("Attempting OCR with %s", engine.name())
                text, confidence, metadata = engine.extract_text(image_bytes, filename)

                # Success criteria
                if text and confidence >= min_confidence:
                    logger.info(
                        "✓ %s succeeded (confidence: %.2f)",
                        engine.name(),
                        confidence,
                    )
                    return text, confidence, engine.name(), metadata

                # Low confidence or empty
                if not text:
                    logger.warning(
                        "%s returned empty text, trying fallback",
                        engine.name(),
                    )
                elif confidence < min_confidence:
                    logger.warning(
                        "%s confidence too low (%.2f < %.2f), trying fallback",
                        engine.name(),
                        confidence,
                        min_confidence,
                    )
                # Fall through to next engine
                continue

            except Exception as exc:
                logger.warning(
                    "✗ %s failed: %s, trying fallback",
                    engine.name(),
                    exc,
                )
                continue

        # All engines exhausted
        raise RuntimeError(
            f"All OCR engines failed or returned low confidence. Available: {[e.name() for e in available_engines]}"
        )
