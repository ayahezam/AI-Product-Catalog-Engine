"""
ExportConnect — Vision / Extraction API routes.
Replaces the Flask pipeline/app.py server (now deprecated).

Routes:
  POST /api/v1/vision/process          ← was POST /process
  POST /api/v1/vision/analyze-quality  ← was POST /analyze-quality
  POST /api/v1/vision/autofill         ← was POST /autofill
  POST /api/v1/vision/enrich           ← was POST /enrich
  GET  /api/v1/vision/debug/env        ← was GET  /debug/env

Removed (replaced by unified frontend flow):
  POST /export/json        → frontend handles download directly
  POST /export/pdf         → catalogue module handles PDF
  POST /forward-to-catalogue → frontend calls /api/v1/catalogue/generate directly
"""

import io
import json
import logging
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from modules.vision.services.ai_structurer import (
    autofill_missing_fields, 
    extract_ai_fields,
    extract_text_from_images  # Added fallback
)
from modules.vision.services.enricher import enrich_fields
from modules.vision.services.merger import merge_results
from modules.vision.services.ocr import extract_text_detailed
from modules.vision.services.preprocessing import assess_image_quality
from modules.vision.services.regex_extractor import extract_regex_fields
from modules.vision.services.rule_mapper import extract_rule_fields
from modules.vision.services.text_cleaner import clean_text
from modules.vision.services.validator import validate_and_score

try:
    from PIL import Image, UnidentifiedImageError
    _PIL_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False
    UnidentifiedImageError = Exception  # type: ignore

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Vision"])

_ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}

# Server-side image cache: { session_id: [bytes, ...] }
_IMAGE_CACHE: dict[str, list[bytes]] = {}


# ── helpers ───────────────────────────────────────────────────────────────────

def _allowed(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in _ALLOWED_EXTENSIONS


def _validate_image(image_bytes: bytes) -> tuple[bool, str]:
    if not _PIL_AVAILABLE:
        return True, "OK"
    try:
        img = Image.open(io.BytesIO(image_bytes))
        w, h = img.size
        if w < 200 or h < 200:
            return False, f"Image too small ({w}×{h} px). Minimum is 200×200."
        return True, "OK"
    except UnidentifiedImageError:
        return False, "Cannot identify image format."
    except OSError as exc:
        return False, f"Cannot read image: {exc}"


def _get_cached_images(session_id: str) -> list[bytes]:
    return _IMAGE_CACHE.get(session_id, [])


# ── POST /analyze-quality ─────────────────────────────────────────────────────

@router.post("/analyze-quality")
async def analyze_quality(
    images: list[UploadFile] = File(...),
):
    """
    Analyze image quality and suggest preprocessing steps.
    Returns quality metrics (blur, brightness, contrast, resolution, rating)
    for each uploaded image.
    """
    results = []
    for f in images:
        if not f.filename:
            continue
        if not _allowed(f.filename):
            results.append({"filename": f.filename, "error": "Unsupported file type"})
            continue

        image_bytes = await f.read()
        ok, msg = _validate_image(image_bytes)
        if not ok:
            results.append({"filename": f.filename, "error": msg})
            continue

        try:
            qm = assess_image_quality(image_bytes)
            steps = {
                "poor":      ["Auto-rotate", "Deskew", "Denoise", "Enhance contrast"],
                "fair":      ["Auto-rotate", "Deskew", "Enhance contrast"],
                "good":      ["Auto-rotate"],
                "excellent": [],
            }.get(qm.quality_rating, [])

            results.append({
                "filename":            f.filename,
                "quality":             qm.quality_rating,
                "blur_score":          round(qm.blur_score, 2),
                "brightness":          round(qm.brightness, 2),
                "contrast":            round(qm.contrast, 2),
                "resolution":          qm.resolution,
                "preprocessing_steps": steps,
            })
        except Exception as exc:
            logger.error("Quality analysis failed for %s: %s", f.filename, exc)
            results.append({"filename": f.filename, "error": f"Analysis failed: {exc}"})

    return {"analysis": results}


# ── POST /process ─────────────────────────────────────────────────────────────

@router.post("/process")
async def process(
    images: list[UploadFile] = File(...),
):
    """
    Main extraction pipeline.
    Accepts one or more product images, runs OCR → regex → rules → AI → merge → validate.
    Returns structured product data with per-field confidence scores and a session_id.
    """
    valid_files: list[tuple[str, bytes]] = []
    warnings: list[str] = []

    for f in images:
        if not f.filename:
            continue
        if not _allowed(f.filename):
            warnings.append(f"{f.filename}: unsupported format (use JPG or PNG).")
            continue

        image_bytes = await f.read()
        ok, msg = _validate_image(image_bytes)
        if not ok:
            warnings.append(f"{f.filename}: {msg}")
            continue

        valid_files.append((f.filename, image_bytes))

    if not valid_files:
        raise HTTPException(
            status_code=422,
            detail={"error": "All images failed validation.", "details": warnings},
        )

    # Parallel OCR using ThreadPoolExecutor (order-preserving via map())
    def _extract_ocr(file_tuple: tuple[str, bytes]) -> tuple[str, dict]:
        filename, image_bytes = file_tuple
        try:
            result = extract_text_detailed(image_bytes, filename=filename)
            logger.info("OCR: %s @ %.0f%% for %s", result["engine"], result["confidence"] * 100, filename)
            return filename, {"text": result["text"], "confidence": result["confidence"], "success": True, "error": None}
        except Exception as exc:
            logger.error("OCR failed for %s: %s", filename, exc)
            return filename, {"text": None, "confidence": 0.0, "success": False, "error": str(exc)}

    max_workers = min(4, len(valid_files))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        ocr_results = list(executor.map(_extract_ocr, valid_files))

    valid_image_bytes: list[bytes] = []
    ocr_segments: list[str] = []
    ocr_confidences: list[float] = []

    for i, (filename, result) in enumerate(ocr_results):
        if result["success"]:
            ocr_segments.append(result["text"])
            ocr_confidences.append(result["confidence"])
            valid_image_bytes.append(valid_files[i][1])
        else:
            warnings.append(f"{filename}: OCR failed — {result['error']}")

    if not ocr_segments:
        logger.warning("All primary OCR attempts failed. Attempting Gemini Vision-to-Text fallback...")
        fallback_text = extract_text_from_images(valid_image_bytes)
        if fallback_text:
            ocr_segments = [fallback_text]
            ocr_confidences = [0.80]  # Assume reasonable confidence for Gemini
            warnings.append("Primary OCR failed; used Gemini Vision fallback.")
        else:
            raise HTTPException(
                status_code=422,
                detail={"error": "All images failed OCR and AI fallback.", "details": warnings},
            )

    avg_ocr_confidence = sum(ocr_confidences) / len(ocr_confidences) if ocr_confidences else 0.80

    raw_text     = "\n".join(ocr_segments)
    cleaned_text = clean_text(raw_text)
    regex_fields = extract_regex_fields(raw_text)
    rule_fields  = extract_rule_fields(cleaned_text)
    ai_fields    = extract_ai_fields(cleaned_text, regex_fields, rule_fields, image_bytes_list=valid_image_bytes)

    merged    = merge_results(regex_fields, rule_fields, ai_fields, ocr_confidence=avg_ocr_confidence, multi_image_data=None)
    validated = validate_and_score(merged)

    # Autofill remaining empty fields via Gemini
    autofill_suggestions = autofill_missing_fields(validated, image_bytes_list=valid_image_bytes)
    field_candidates = validated["metadata"].get("field_candidates", {})

    for dotted_field, ai_value in autofill_suggestions.items():
        if dotted_field not in field_candidates:
            field_candidates[dotted_field] = [{"value": str(ai_value), "confidence": 0.70, "source": "ai"}]
        else:
            ai_exists = any(
                str(c.get("value", "")).lower() == str(ai_value).lower()
                for c in field_candidates[dotted_field]
            )
            if not ai_exists:
                field_candidates[dotted_field].append({"value": str(ai_value), "confidence": 0.70, "source": "ai"})

    validated["metadata"]["field_candidates"] = field_candidates

    session_id = str(uuid.uuid4())
    _IMAGE_CACHE[session_id] = valid_image_bytes

    return {
        "ocr_text":         raw_text,
        "result":           validated,
        "field_candidates": field_candidates,
        "warnings":         warnings,
        "session_id":       session_id,
    }


# ── POST /autofill ────────────────────────────────────────────────────────────

class AutofillRequest(BaseModel):
    session_id:   str
    product_data: dict


@router.post("/autofill")
async def autofill(body: AutofillRequest):
    """
    Bulk-fill all empty fields via Gemini in one call.
    Uses the cached images from the session established by /process.
    """
    image_bytes_list = _get_cached_images(body.session_id)
    if not image_bytes_list:
        logger.warning("/autofill: no cached images for session_id=%s", body.session_id)

    suggestions = autofill_missing_fields(body.product_data, image_bytes_list)
    return {"suggestions": suggestions}


# ── POST /enrich ──────────────────────────────────────────────────────────────

class EnrichRequest(BaseModel):
    product_data: dict


@router.post("/enrich")
async def enrich(body: EnrichRequest):
    """
    Generate AI-enriched description, key_features, and marketing text.
    """
    return enrich_fields(body.product_data)


# ── POST /regenerate-field ───────────────────────────────────────────────────

class RegenerateFieldRequest(BaseModel):
    session_id: str
    field_name: str
    product_data: dict

@router.post("/regenerate-field")
async def regenerate_field(body: RegenerateFieldRequest):
    """
    Targeted regeneration of a single field using Vision + RAG.
    """
    image_bytes_list = _get_cached_images(body.session_id)
    
    # Build context from product data
    # Handle both nested (service) and flat (frontend) data structures
    general_info = body.product_data.get("general_info", {})
    if isinstance(general_info, dict):
        name = general_info.get("product_name", body.product_data.get("product_name_fr", "product"))
        brand = general_info.get("brand", body.product_data.get("brand", ""))
    else:
        name = body.product_data.get("product_name_fr", "product")
        brand = body.product_data.get("brand", "")
        
    context = f"Product: {brand} {name}"
    
    from modules.vision.services.ai_structurer import suggest_missing_field
    new_value = suggest_missing_field(body.field_name, context, image_bytes_list)
    
    return {"field_name": body.field_name, "new_value": new_value}


# ── GET /debug/env ────────────────────────────────────────────────────────────

@router.get("/debug/env")
async def debug_env():
    """
    Diagnostic endpoint — shows the exact key values the app sees at request time.
    Remove or protect this route before deploying to production.
    """
    from google import genai
    from google.genai import types

    ocr_key    = os.environ.get("OCR_API_KEY", "")
    gemini_key = os.environ.get("GEMINI_OCR_API_KEY", "") or os.environ.get("GEMINI_API_KEY", "")
    model      = os.environ.get("GEMINI_OCR_MODEL", "gemini-2.0-flash-lite")

    info = {
        "GEMINI_OCR_API_KEY": {
            "set":    bool(os.environ.get("GEMINI_OCR_API_KEY", "")),
            "length": len(os.environ.get("GEMINI_OCR_API_KEY", "")),
            "prefix": (os.environ.get("GEMINI_OCR_API_KEY", "")[:8] + "...")
                      if os.environ.get("GEMINI_OCR_API_KEY", "") else "EMPTY",
        },
        "OCR_API_KEY": {
            "set":    bool(ocr_key),
            "length": len(ocr_key),
            "prefix": (ocr_key[:6] + "...") if ocr_key else "EMPTY",
        },
        "GEMINI_OCR_MODEL": model,
    }

    # Live Gemini test
    try:
        client = genai.Client(api_key=gemini_key)
        resp   = client.models.generate_content(
            model=model,
            contents=["Reply with the single word: OK"],
            config=types.GenerateContentConfig(temperature=0.0),
        )
        info["gemini_live_test"] = "PASS — " + resp.text.strip()
    except Exception as exc:
        info["gemini_live_test"] = "FAIL — " + str(exc)

    return info
