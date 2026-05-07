"""
Image Preprocessing Module.

Handles image quality enhancement before OCR:
- Auto-rotation (EXIF + angle detection)
- Deskewing (fixing tilted text)
- Contrast enhancement (CLAHE)
- Denoising
- Brightness/contrast adjustment for low-quality images
- Grayscale conversion
- Quality assessment

This module is modular and can be enabled/disabled per-call.
All preprocessing is non-destructive (returns new bytes, doesn't modify original).
"""

import io
import logging
from typing import Tuple, Optional

import cv2
import numpy as np
from PIL import Image, ImageOps, ImageEnhance

logger = logging.getLogger(__name__)


class ImageQualityMetrics:
    """Dataclass for image quality assessment."""

    def __init__(self):
        self.blur_score = 0.0  # Higher = blurrier
        self.brightness = 0.0  # 0-255 average
        self.contrast = 0.0  # std dev of pixel values
        self.resolution = (0, 0)  # (width, height)
        self.is_dark = False
        self.is_bright = False
        self.is_blurry = False
        self.quality_rating = "unknown"  # poor, fair, good, excellent

    def __repr__(self):
        return (
            f"ImageQualityMetrics(blur={self.blur_score:.2f}, "
            f"brightness={self.brightness:.0f}, contrast={self.contrast:.2f}, "
            f"rating={self.quality_rating}, resolution={self.resolution})"
        )


# ═══════════════════════════════════════════════════════════════════════════════
# Quality Assessment Functions
# ═══════════════════════════════════════════════════════════════════════════════


def assess_image_quality(image_bytes: bytes) -> ImageQualityMetrics:
    """
    Assess image quality and return metrics.

    Returns:
        ImageQualityMetrics object with blur_score, brightness, contrast, resolution
    """
    metrics = ImageQualityMetrics()

    try:
        img = Image.open(io.BytesIO(image_bytes))
        img_cv = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

        # Resolution
        h, w = img_cv.shape[:2]
        metrics.resolution = (w, h)

        # Convert to grayscale for analysis
        gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)

        # Brightness (average pixel value)
        metrics.brightness = float(np.mean(gray))

        # Contrast (standard deviation)
        metrics.contrast = float(np.std(gray))

        # Blur detection (Laplacian variance)
        laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        metrics.blur_score = float(laplacian_var)

        # Quality checks
        metrics.is_dark = metrics.brightness < 50
        metrics.is_bright = metrics.brightness > 200
        metrics.is_blurry = metrics.blur_score < 100  # Threshold for blurriness

        # Overall quality rating
        if metrics.is_blurry or metrics.resolution[0] < 200 or metrics.resolution[1] < 200:
            metrics.quality_rating = "poor"
        elif metrics.is_dark or metrics.is_bright or metrics.blur_score < 200:
            metrics.quality_rating = "fair"
        elif metrics.blur_score < 500:
            metrics.quality_rating = "good"
        else:
            metrics.quality_rating = "excellent"

        logger.info("Image quality: %s", metrics)

    except Exception as exc:
        logger.warning("Failed to assess image quality: %s", exc)

    return metrics


# ═══════════════════════════════════════════════════════════════════════════════
# Preprocessing Functions
# ═══════════════════════════════════════════════════════════════════════════════


def auto_rotate(image_bytes: bytes) -> bytes:
    """
    Auto-rotate image based on EXIF orientation.
    Uses PIL's ImageOps.exif_transpose (simple, reliable).

    Args:
        image_bytes: Raw image data

    Returns:
        Rotated image bytes
    """
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img = ImageOps.exif_transpose(img)  # Handles EXIF rotation
        logger.debug("Auto-rotation applied (or not needed)")
        return img_to_bytes(img)
    except Exception as exc:
        logger.warning("Auto-rotation failed: %s, returning original", exc)
        return image_bytes


def deskew(image_bytes: bytes) -> bytes:
    """
    Detect and fix skewed/tilted text using angle detection.

    Args:
        image_bytes: Raw image data

    Returns:
        Deskewed image bytes
    """
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img_cv = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)

        # Canny edge detection
        edges = cv2.Canny(gray, 50, 150)

        # Hough line transform to detect skew angle
        lines = cv2.HoughLines(edges, 1, np.pi / 180, 100)

        if lines is None:
            logger.debug("No text lines detected, skipping deskew")
            return image_bytes

        # Extract angles and calculate average skew
        angles = []
        for line in lines:
            rho, theta = line[0]
            angle = np.degrees(theta) if theta < np.pi / 2 else np.degrees(theta) - 180
            angles.append(angle)

        avg_angle = np.mean(angles)

        # Only rotate if significant skew detected (> 2 degrees)
        if abs(avg_angle) > 2:
            logger.debug("Deskewing detected angle: %.2f degrees", avg_angle)
            h, w = img_cv.shape[:2]
            center = (w // 2, h // 2)
            matrix = cv2.getRotationMatrix2D(center, avg_angle, 1.0)
            rotated = cv2.warpAffine(img_cv, matrix, (w, h), borderMode=cv2.BORDER_REFLECT)
            img_cv = rotated
        else:
            logger.debug("Skew angle too small (%.2f°), skipping deskew", avg_angle)

        img = Image.fromarray(cv2.cvtColor(img_cv, cv2.COLOR_BGR2RGB))
        return img_to_bytes(img)

    except Exception as exc:
        logger.warning("Deskewing failed: %s, returning original", exc)
        return image_bytes


def enhance_contrast(image_bytes: bytes, method: str = "clahe") -> bytes:
    """
    Enhance image contrast for better OCR.

    Args:
        image_bytes: Raw image data
        method: 'clahe' (adaptive, recommended) or 'pil' (simple PIL enhancement)

    Returns:
        Enhanced image bytes
    """
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img_cv = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

        if method == "clahe":
            # CLAHE (Contrast Limited Adaptive Histogram Equalization)
            gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)
            clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
            enhanced_gray = clahe.apply(gray)
            # Convert back to BGR
            enhanced_cv = cv2.cvtColor(enhanced_gray, cv2.COLOR_GRAY2BGR)
            logger.debug("Contrast enhanced using CLAHE")
        else:  # PIL method
            enhanced = ImageEnhance.Contrast(img).enhance(1.5)
            enhanced_cv = cv2.cvtColor(np.array(enhanced), cv2.COLOR_RGB2BGR)
            logger.debug("Contrast enhanced using PIL")

        img = Image.fromarray(cv2.cvtColor(enhanced_cv, cv2.COLOR_BGR2RGB))
        return img_to_bytes(img)

    except Exception as exc:
        logger.warning("Contrast enhancement failed: %s, returning original", exc)
        return image_bytes


def denoise(image_bytes: bytes, strength: int = 10) -> bytes:
    """
    Reduce noise in image using Non-Local Means Denoising.

    Args:
        image_bytes: Raw image data
        strength: Denoising strength (1-15, higher = more aggressive)

    Returns:
        Denoised image bytes
    """
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img_cv = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

        # Non-Local Means Denoising
        denoised = cv2.fastNlMeansDenoisingColored(
            img_cv,
            None,
            h=strength,  # Filter strength
            hForColorComponents=strength,
            templateWindowSize=7,
            searchWindowSize=21,
        )

        logger.debug("Image denoised with strength %d", strength)
        img = Image.fromarray(cv2.cvtColor(denoised, cv2.COLOR_BGR2RGB))
        return img_to_bytes(img)

    except Exception as exc:
        logger.warning("Denoising failed: %s, returning original", exc)
        return image_bytes


def adjust_brightness_contrast(
    image_bytes: bytes,
    brightness_factor: float = 1.0,
    contrast_factor: float = 1.0,
) -> bytes:
    """
    Adjust brightness and contrast dynamically.

    Args:
        image_bytes: Raw image data
        brightness_factor: 1.0 = no change, < 1.0 = darker, > 1.0 = brighter
        contrast_factor: 1.0 = no change, < 1.0 = less contrast, > 1.0 = more contrast

    Returns:
        Adjusted image bytes
    """
    try:
        img = Image.open(io.BytesIO(image_bytes))

        if brightness_factor != 1.0:
            enhancer = ImageEnhance.Brightness(img)
            img = enhancer.enhance(brightness_factor)
            logger.debug("Brightness adjusted by %.2fx", brightness_factor)

        if contrast_factor != 1.0:
            enhancer = ImageEnhance.Contrast(img)
            img = enhancer.enhance(contrast_factor)
            logger.debug("Contrast adjusted by %.2fx", contrast_factor)

        return img_to_bytes(img)

    except Exception as exc:
        logger.warning("Brightness/contrast adjustment failed: %s, returning original", exc)
        return image_bytes


def to_grayscale(image_bytes: bytes) -> bytes:
    """
    Convert image to grayscale (can improve OCR for some documents).

    Args:
        image_bytes: Raw image data

    Returns:
        Grayscale image bytes
    """
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img = img.convert("L")
        logger.debug("Image converted to grayscale")
        return img_to_bytes(img)
    except Exception as exc:
        logger.warning("Grayscale conversion failed: %s, returning original", exc)
        return image_bytes


# ═══════════════════════════════════════════════════════════════════════════════
# Adaptive Preprocessing Pipeline
# ═══════════════════════════════════════════════════════════════════════════════


def preprocess_adaptive(image_bytes: bytes, force_grayscale: bool = False) -> Tuple[bytes, dict]:
    """
    Adaptive preprocessing pipeline.
    Applies different preprocessing steps based on image quality assessment.

    Steps:
    1. Assess quality
    2. Auto-rotate
    3. Deskew if needed
    4. Denoise if noisy
    5. Enhance contrast
    6. Adjust brightness if too dark/bright
    7. Optional grayscale conversion

    Args:
        image_bytes: Raw image data
        force_grayscale: Force grayscale output

    Returns:
        Tuple of (preprocessed_bytes, metadata_dict)
    """
    metadata = {
        "steps_applied": [],
        "quality_before": None,
        "quality_after": None,
    }

    try:
        # Step 0: Assess initial quality
        quality_before = assess_image_quality(image_bytes)
        metadata["quality_before"] = str(quality_before)

        processed = image_bytes

        # Step 1: Auto-rotate
        processed = auto_rotate(processed)
        metadata["steps_applied"].append("auto_rotate")

        # Step 2: Deskew (always try, it's harmless)
        processed = deskew(processed)
        metadata["steps_applied"].append("deskew")

        # Step 3: Denoise if image is noisy
        noise_strength = 8 if quality_before.quality_rating in ["fair", "poor"] else 0
        if noise_strength > 0:
            processed = denoise(processed, strength=noise_strength)
            metadata["steps_applied"].append(f"denoise({noise_strength})")

        # Step 4: Enhance contrast (always beneficial)
        processed = enhance_contrast(processed, method="clahe")
        metadata["steps_applied"].append("enhance_contrast_clahe")

        # Step 5: Adjust brightness if too dark/bright
        if quality_before.is_dark:
            processed = adjust_brightness_contrast(processed, brightness_factor=1.3)
            metadata["steps_applied"].append("brighten")
        elif quality_before.is_bright:
            processed = adjust_brightness_contrast(processed, brightness_factor=0.9)
            metadata["steps_applied"].append("darken")

        # Step 6: Optional grayscale
        if force_grayscale:
            processed = to_grayscale(processed)
            metadata["steps_applied"].append("grayscale")

        # Step 7: Re-assess quality
        quality_after = assess_image_quality(processed)
        metadata["quality_after"] = str(quality_after)

        logger.info(
            "Preprocessing complete. Quality: %s → %s. Steps: %s",
            quality_before.quality_rating,
            quality_after.quality_rating,
            ", ".join(metadata["steps_applied"]),
        )

        return processed, metadata

    except Exception as exc:
        logger.error("Adaptive preprocessing failed: %s", exc)
        return image_bytes, metadata


def preprocess_custom(
    image_bytes: bytes,
    do_rotate: bool = True,
    do_deskew: bool = True,
    do_denoise: bool = True,
    do_enhance_contrast: bool = True,
    do_grayscale: bool = False,
) -> Tuple[bytes, dict]:
    """
    Custom preprocessing pipeline.
    Allows caller to specify exactly which steps to apply.

    Args:
        image_bytes: Raw image data
        do_rotate: Apply auto-rotation
        do_deskew: Apply deskew
        do_denoise: Apply denoising
        do_enhance_contrast: Enhance contrast
        do_grayscale: Convert to grayscale

    Returns:
        Tuple of (preprocessed_bytes, metadata_dict)
    """
    metadata = {"steps_applied": []}
    processed = image_bytes

    try:
        if do_rotate:
            processed = auto_rotate(processed)
            metadata["steps_applied"].append("auto_rotate")

        if do_deskew:
            processed = deskew(processed)
            metadata["steps_applied"].append("deskew")

        if do_denoise:
            processed = denoise(processed)
            metadata["steps_applied"].append("denoise")

        if do_enhance_contrast:
            processed = enhance_contrast(processed)
            metadata["steps_applied"].append("contrast_enhancement")

        if do_grayscale:
            processed = to_grayscale(processed)
            metadata["steps_applied"].append("grayscale")

        logger.info("Custom preprocessing applied: %s", ", ".join(metadata["steps_applied"]))
        return processed, metadata

    except Exception as exc:
        logger.error("Custom preprocessing failed: %s", exc)
        return image_bytes, metadata


# ═══════════════════════════════════════════════════════════════════════════════
# Utility Functions
# ═══════════════════════════════════════════════════════════════════════════════


def img_to_bytes(img: Image.Image) -> bytes:
    """Convert PIL Image to bytes."""
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=95)
    return buffer.getvalue()
