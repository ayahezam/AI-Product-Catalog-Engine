"""
ExportConnect — Image extraction endpoint.
POST /extract accepts images, runs OCR→regex→rules→Gemini→merge→validate,
returns structured fields with per-field {value, confidence, source}.
"""

import io
import logging

import structlog
from fastapi import APIRouter, File, Form, HTTPException, UploadFile, Depends
from typing import Any

from pydantic import BaseModel

from api.dependencies import get_app_settings
from config import Settings
from core.auth.models import User
from core.auth.deps import get_current_user

logger = structlog.get_logger(__name__)

router = APIRouter(tags=["Extraction"])


class ExtractedField(BaseModel):
    value: Any = None
    confidence: float = 0.0
    source: str = ""


class ExtractionResponse(BaseModel):
    success: bool
    fields: dict[str, ExtractedField]
    missing_fields: list[str] = []
    overall_confidence: float = 0.0
    ocr_text: str = ""
    ocr_confidence: float = 0.0
    ocr_engine: str = ""
    warnings: list[str] = []
    extraction_session_id: str = ""


@router.post("/extract", response_model=ExtractionResponse)
async def extract_product_data(
    product_photos: list[UploadFile] = File(default=[]),
    settings: Settings = Depends(get_app_settings),
):
    """
    Accept product photos, run the full extraction pipeline:
    OCR → clean → regex → rules → Gemini AI → merge → validate.
    Returns structured fields with per-field confidence and source.
    """
    if not product_photos:
        raise HTTPException(status_code=422, detail="At least one product photo is required")

    if len(product_photos) > 10:
        raise HTTPException(status_code=422, detail="Maximum 10 images allowed")

    # Read all images into memory
    images_bytes: list[bytes] = []
    filenames: list[str] = []
    for photo in product_photos:
        if photo.filename:
            ext = photo.filename.rsplit(".", 1)[-1].lower() if "." in photo.filename else ""
            if ext not in settings.allowed_image_ext_list:
                raise HTTPException(
                    status_code=422,
                    detail=f"Invalid image format '{ext}' for {photo.filename}. Allowed: {settings.ALLOWED_IMAGE_EXTENSIONS}",
                )
            content = await photo.read()
            images_bytes.append(content)
            filenames.append(photo.filename)

    try:
        result = run_extraction_pipeline(images_bytes, filenames)
        return result
    except Exception as exc:
        logger.error("extraction_failed", error=str(exc))
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(exc)}")


def run_extraction_pipeline(
    images_bytes: list[bytes],
    filenames: list[str],
) -> ExtractionResponse:
    """
    Synchronous extraction pipeline: OCR → clean → regex → rules → AI → merge → validate.
    """
    import uuid
    from modules.catalogue.services.extraction.ocr import OCRPipeline
    from modules.catalogue.services.extraction.text_cleaner import clean_text
    from modules.catalogue.services.extraction.regex_extractor import extract_regex_fields
    from modules.catalogue.services.extraction.rule_mapper import extract_rule_fields
    from modules.catalogue.services.extraction.ai_structurer import extract_ai_fields
    from modules.catalogue.services.extraction.merger import merge_results
    from modules.catalogue.services.extraction.validator import validate_and_score

    pipeline = OCRPipeline(max_retries=1, enable_preprocessing=False, fast_mode=True)

    # Stage 1: OCR on each image
    all_ocr_texts = []
    total_confidence = 0.0
    last_engine = ""
    warnings: list[str] = []

    for img_bytes, fname in zip(images_bytes, filenames):
        try:
            ocr_result = pipeline.extract_text(img_bytes, filename=fname, min_confidence=0.3)
            all_ocr_texts.append(ocr_result["text"])
            total_confidence += ocr_result["confidence"]
            last_engine = ocr_result.get("engine", "unknown")
        except RuntimeError as exc:
            warnings.append(f"OCR failed for {fname}: {exc}")
            all_ocr_texts.append("")

    combined_text = "\n".join(t for t in all_ocr_texts if t)
    ocr_confidence = total_confidence / len(images_bytes) if images_bytes else 0.0

    if not combined_text:
        return ExtractionResponse(
            success=False,
            fields={},
            warnings=warnings + ["No text could be extracted from the images"],
            ocr_text="",
            ocr_confidence=ocr_confidence,
            ocr_engine=last_engine,
            extraction_session_id=str(uuid.uuid4()),
        )

    # Stage 2: Clean text
    clean_ocr = clean_text(combined_text)

    # Stage 3: Regex extraction
    regex_fields = extract_regex_fields(clean_ocr)

    # Stage 4: Rule-based extraction
    rule_fields = extract_rule_fields(clean_ocr)

    # Stage 5: Gemini AI extraction (uses images directly)
    ai_fields = extract_ai_fields(
        text=clean_ocr,
        regex_fields=regex_fields,
        rule_fields=rule_fields,
        image_bytes_list=images_bytes,
    )
    if "_error" in ai_fields and ai_fields["_error"]:
        warnings.append(f"AI extraction note: {ai_fields['_error']}")

    # Stage 6: Merge with confidence-based selection
    merged = merge_results(
        regex_fields=regex_fields,
        rule_fields=rule_fields,
        ai_fields=ai_fields,
        ocr_confidence=ocr_confidence,
    )

    # Stage 7: Validate and score
    validated = validate_and_score(merged)

    # Stage 7b: Hallucination guard — only strictly guard fields prone to hallucination (hs_code, price).
    # For most fields, trust AI since it reads the image directly (OCR may miss things).
    ocr_lower = clean_ocr.lower()
    metadata = validated.setdefault("metadata", {})
    sources = metadata.get("sources", {})
    confidence_scores = metadata.get("confidence_score", {})
    for section, key, strict in [
        ("general_info", "hs_code", True),
        ("general_info", "product_name", False),
        ("general_info", "brand", False),
        ("general_info", "origin", False),
        ("technical_specs", "net_weight", False),
        ("technical_specs", "dimensions", False),
        ("technical_specs", "storage_conditions", False),
        ("technical_specs", "ingredients", False),
        ("logistics", "packaging", False),
        ("pricing", "price", True),
        ("pricing", "currency", False),
        ("pricing", "MOQ", False),
        ("contacts", "email", False),
        ("contacts", "phone", False),
        ("contacts", "website", False),
    ]:
        dotted = f"{section}.{key}"
        if sources.get(dotted) == "ai":
            value = validated.get(section, {}).get(key)
            if value is None or value == "" or value == []:
                continue
            if isinstance(value, str):
                val_lower = value.lower().strip()
                if not val_lower:
                    continue
                if strict:
                    if val_lower not in ocr_lower and len(val_lower) > 3:
                        warnings.append(f"AI hallucination guard: '{dotted}' value '{value}' not found in OCR text — discarding")
                        validated[section][key] = "" if key != "certifications" else []
                        sources.pop(dotted, None)
                        confidence_scores.pop(dotted, None)
                        continue
                # For non-strict fields, just note it but keep the value
                elif val_lower not in ocr_lower and len(val_lower) > 3:
                    warnings.append(f"AI value for '{dotted}' not found in OCR text — may come from image alone (keeping)")
                    # Optionally reduce confidence slightly
                    if dotted in confidence_scores:
                        confidence_scores[dotted] = max(0.5, confidence_scores[dotted] * 0.9)
            elif isinstance(value, list):
                filtered = [v for v in value if isinstance(v, str) and v.lower().strip() in ocr_lower]
                if filtered != value:
                    validated[section][key] = filtered if filtered else ([] if key == "certifications" else "")

    # Stage 8: Flatten to dotted fields with {value, confidence, source}
    fields: dict[str, ExtractedField] = {}
    for section in ("general_info", "technical_specs", "logistics", "pricing", "description", "contacts"):
        section_data = validated.get(section, {})
        if isinstance(section_data, dict):
            for key, value in section_data.items():
                if key in ("metadata",):
                    continue
                dotted = f"{section}.{key}"
                confidence = validated.get("metadata", {}).get("confidence_score", {}).get(dotted, 0.0)
                source = validated.get("metadata", {}).get("sources", {}).get(dotted, "")
                fields[dotted] = ExtractedField(
                    value=value if value != "" and value != [] else None,
                    confidence=round(confidence, 2),
                    source=source,
                )

    missing = validated.get("metadata", {}).get("missing_fields", [])
    overall_conf = validated.get("metadata", {}).get("overall_confidence", 0.0)

    return ExtractionResponse(
        success=True,
        fields=fields,
        missing_fields=missing,
        overall_confidence=round(overall_conf, 2),
        ocr_text=clean_ocr,
        ocr_confidence=round(ocr_confidence, 2),
        ocr_engine=last_engine,
        warnings=warnings,
        extraction_session_id=str(uuid.uuid4()),
    )
