"""
Flask application — AI Product Data Sheet Generator pipeline.
"""
# load_dotenv MUST be called before any other project import
import os
from pathlib import Path
from dotenv import load_dotenv

# override=True forces .env values to win even if the shell already
# exported the same variable name with a different (possibly wrong) value.
load_dotenv(Path(__file__).parent / ".env", override=True)

# ── stdlib ────────────────────────────────────────────────────────────────────
import io
import json
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx  # for OCR→Catalogue bridge

# ── third-party ───────────────────────────────────────────────────────────────
from flask import Flask, jsonify, make_response, render_template, request, send_file

# ── project modules (imported AFTER load_dotenv so their lazy reads work) ─────
from modules.ai_structurer import (
    autofill_missing_fields,
    extract_ai_fields,
)
from modules.enricher import enrich_fields
from modules.merger import merge_results
from modules.ocr import extract_text_detailed
from modules.pdf_generator import generate_pdf
from modules.preprocessing import assess_image_quality
from modules.regex_extractor import extract_regex_fields
from modules.rule_mapper import extract_rule_fields
from modules.text_cleaner import clean_text
from modules.validator import validate_and_score

try:
    from PIL import Image, UnidentifiedImageError
    _PIL_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False
    UnidentifiedImageError = Exception  # type: ignore

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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


# ── routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    html = render_template("index.html")
    resp = make_response(html)
    resp.headers["Content-Type"] = "text/html; charset=utf-8"
    return resp


@app.route("/debug/env")
def debug_env():
    """
    Diagnostic route — shows the exact key values the app sees at request time.
    Remove or protect this route before deploying to production.
    GET http://localhost:5000/debug/env
    """
    from google import genai
    from google.genai import types

    gemini_key = os.environ.get("GEMINI_API_KEY", "")
    ocr_key    = os.environ.get("OCR_API_KEY", "")

    info = {
        "GEMINI_API_KEY": {
            "set":    bool(gemini_key),
            "length": len(gemini_key),
            "prefix": (gemini_key[:8] + "...") if gemini_key else "EMPTY",
            "starts_with_AIza": gemini_key.startswith("AIza"),
        },
        "OCR_API_KEY": {
            "set":    bool(ocr_key),
            "length": len(ocr_key),
            "prefix": (ocr_key[:6] + "...") if ocr_key else "EMPTY",
        },
        "GEMINI_MODEL": os.environ.get("GEMINI_MODEL", "(default)"),
        "GOOGLE_APPLICATION_CREDENTIALS": os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "NOT SET"),
        "dotenv_file": str(Path(__file__).parent / ".env"),
        "dotenv_file_exists": (Path(__file__).parent / ".env").exists(),
    }

    # Live Gemini test
    try:
        client = genai.Client(api_key=gemini_key)
        resp   = client.models.generate_content(
            model=os.environ.get("GEMINI_MODEL", "gemini-2.0-flash-lite"),
            contents=["Reply with the single word: OK"],
            config=types.GenerateContentConfig(temperature=0.0),
        )
        info["gemini_live_test"] = "PASS — " + resp.text.strip()
    except Exception as exc:
        info["gemini_live_test"] = "FAIL — " + str(exc)

    return jsonify(info)


@app.route("/analyze-quality", methods=["POST"])
def analyze_quality():
    """
    Analyze image quality and suggest preprocessing steps.
    Accepts multipart form data with 'images' field.
    Returns quality metrics for each image.
    """
    if "images" not in request.files:
        return jsonify({"error": "No 'images' field in request."}), 400

    files = [f for f in request.files.getlist("images") if f.filename]
    if not files:
        return jsonify({"error": "No image files provided."}), 400

    results = []
    for f in files:
        if not _allowed(f.filename):
            results.append({
                "filename": f.filename,
                "error": "Unsupported file type"
            })
            continue

        image_bytes = f.read()
        ok, msg = _validate_image(image_bytes)
        if not ok:
            results.append({
                "filename": f.filename,
                "error": msg
            })
            continue

        try:
            quality_metrics = assess_image_quality(image_bytes)
            
            # Determine which preprocessing steps will be applied
            preprocessing_steps = []
            if quality_metrics.quality_rating == "poor":
                preprocessing_steps = ["Auto-rotate", "Deskew", "Denoise", "Enhance contrast"]
            elif quality_metrics.quality_rating == "fair":
                preprocessing_steps = ["Auto-rotate", "Deskew", "Enhance contrast"]
            elif quality_metrics.quality_rating == "good":
                preprocessing_steps = ["Auto-rotate"]
            # excellent: no preprocessing needed
            
            results.append({
                "filename": f.filename,
                "quality": quality_metrics.quality_rating,
                "blur_score": round(quality_metrics.blur_score, 2),
                "brightness": round(quality_metrics.brightness, 2),
                "contrast": round(quality_metrics.contrast, 2),
                "resolution": quality_metrics.resolution,
                "preprocessing_steps": preprocessing_steps
            })
        except Exception as exc:
            logger.error("Quality analysis failed for %s: %s", f.filename, exc)
            results.append({
                "filename": f.filename,
                "error": f"Analysis failed: {exc}"
            })

    return jsonify({"analysis": results})


@app.route("/process", methods=["POST"])
def process():
    if "images" not in request.files:
        return jsonify({"error": "No 'images' field in request."}), 400

    files = [f for f in request.files.getlist("images") if f.filename]
    if not files:
        return jsonify({"error": "No images provided."}), 400

    # Pre-validate and prepare files
    valid_files = []
    warnings: list[str] = []

    for f in files:
        if not _allowed(f.filename):
            warnings.append(f"{f.filename}: unsupported format (use JPG or PNG).")
            continue

        image_bytes = f.read()
        ok, msg = _validate_image(image_bytes)
        if not ok:
            warnings.append(f"{f.filename}: {msg}")
            continue

        valid_files.append((f.filename, image_bytes))

    if not valid_files:
        return jsonify({"error": "All images failed validation.", "details": warnings}), 422

    # Parallel OCR extraction using ThreadPoolExecutor with order preservation
    valid_image_bytes = []
    ocr_segments: list[str] = []
    ocr_confidences: list[float] = []  # Track OCR confidence per image

    def extract_ocr_for_parallel(file_tuple: tuple[str, bytes]) -> tuple[str, dict]:
        """Extract OCR from a single image (for parallel execution)."""
        filename, image_bytes = file_tuple
        try:
            result = extract_text_detailed(image_bytes, filename=filename)
            text = result["text"]
            confidence = result["confidence"]
            engine = result["engine"]
            logger.info(f"OCR: {engine} @ {confidence:.0%} for {filename}")
            return filename, {
                "text": text,
                "confidence": confidence,
                "engine": engine,
                "success": True,
                "error": None
            }
        except Exception as exc:
            logger.error(f"OCR failed for {filename}: {exc}")
            return filename, {
                "text": None,
                "confidence": 0.0,
                "success": False,
                "error": str(exc)
            }

    # Process images in parallel with order preservation (max 4 workers)
    max_workers = min(4, len(valid_files))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Use map() to preserve original order
        results = list(executor.map(extract_ocr_for_parallel, valid_files))

    # Process results in original order
    for i, (filename, result) in enumerate(results):
        if result["success"]:
            ocr_segments.append(result["text"])
            ocr_confidences.append(result["confidence"])
            # Get the image bytes for this file (from original valid_files order)
            valid_image_bytes.append(valid_files[i][1])
        else:
            warnings.append(f"{filename}: OCR failed — {result['error']}")
    
    # Calculate average OCR confidence
    avg_ocr_confidence = sum(ocr_confidences) / len(ocr_confidences) if ocr_confidences else 1.0

    if not ocr_segments:
        return jsonify({"error": "All images failed OCR.", "details": warnings}), 422

    raw_text     = "\n".join(ocr_segments)
    cleaned_text = clean_text(raw_text)
    regex_fields = extract_regex_fields(raw_text)
    rule_fields  = extract_rule_fields(cleaned_text)
    ai_fields    = extract_ai_fields(
        cleaned_text, regex_fields, rule_fields,
        image_bytes_list=valid_image_bytes,
    )

    # Pass OCR confidence to merger (weights regex/rules by quality)
    merged    = merge_results(
        regex_fields, rule_fields, ai_fields,
        ocr_confidence=avg_ocr_confidence,
        multi_image_data=None  # Multi-image consistency for future enhancement
    )
    validated = validate_and_score(merged)

    # Auto-fill missing fields with Gemini (new behavior)
    autofill_suggestions = autofill_missing_fields(validated, image_bytes_list=valid_image_bytes)
    logger.info(f"[DEBUG] autofill_suggestions: {autofill_suggestions}")
    
    # Merge autofill suggestions into field_candidates as additional options
    field_candidates = validated["metadata"].get("field_candidates", {})
    logger.info(f"[DEBUG] field_candidates before merge: {field_candidates}")
    for dotted_field, ai_value in autofill_suggestions.items():
        if dotted_field not in field_candidates:
            # Create new candidate entry if field doesn't have options yet
            field_candidates[dotted_field] = [
                {
                    "value": str(ai_value),
                    "confidence": 0.70,
                    "source": "ai"
                }
            ]
        else:
            # Add AI suggestion as additional candidate
            # Check if this AI value already exists
            ai_exists = any(
                str(c.get("value", "")).lower() == str(ai_value).lower()
                for c in field_candidates[dotted_field]
            )
            if not ai_exists:
                field_candidates[dotted_field].append({
                    "value": str(ai_value),
                    "confidence": 0.70,
                    "source": "ai"
                })
    
    validated["metadata"]["field_candidates"] = field_candidates
    logger.info(f"[DEBUG] field_candidates after merge: {field_candidates}")
    
    session_id = str(uuid.uuid4())
    _IMAGE_CACHE[session_id] = valid_image_bytes

    return jsonify({
        "ocr_text":         raw_text,
        "result":           validated,
        "field_candidates": field_candidates,
        "warnings":         warnings,
        "session_id":       session_id,
    })


@app.route("/autofill", methods=["POST"])
def autofill():
    """
    Bulk-fill all empty fields via Gemini in one call.
    Body: { "session_id": "...", "product_data": { ... } }
    """
    body         = request.get_json(silent=True) or {}
    session_id   = body.get("session_id", "")
    product_data = body.get("product_data", {})

    image_bytes_list = _get_cached_images(session_id)
    if not image_bytes_list:
        logger.warning("/autofill: no cached images for session_id=%s", session_id)

    suggestions = autofill_missing_fields(product_data, image_bytes_list)
    return jsonify({"suggestions": suggestions})




@app.route("/enrich", methods=["POST"])
def enrich():
    body         = request.get_json(silent=True) or {}
    product_data = body.get("product_data", {})
    return jsonify(enrich_fields(product_data))


@app.route("/export/json", methods=["POST"])
def export_json():
    body         = request.get_json(silent=True) or {}
    product_data = body.get("product_data", {})
    payload      = json.dumps(product_data, indent=2, ensure_ascii=False)
    return app.response_class(
        response=payload,
        status=200,
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=product_data.json"},
    )


@app.route("/export/pdf", methods=["POST"])
def export_pdf():
    body         = request.get_json(silent=True) or {}
    product_data = body.get("product_data", {})
    pdf_bytes    = generate_pdf(product_data)
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name="product_tds.pdf",
    )


# ── OCR → Catalogue Engine Bridge ────────────────────────────────────────────

CATALOGUE_ENGINE_URL = os.getenv("CATALOGUE_ENGINE_URL", "http://localhost:8000")

@app.route("/forward-to-catalogue", methods=["POST"])
def forward_to_catalogue():
    """
    Bridge endpoint: Takes structured product data from the OCR pipeline
    and forwards it to the FastAPI catalogue engine to generate a professional
    multilingual PDF catalogue.

    Body (JSON):
    {
        "product_data": { ...validated product fields... },
        "company_name": "ACME Export",
        "target_languages": ["en", "ar", "es"],
        "session_id": "..."
    }
    """
    body         = request.get_json(silent=True) or {}
    product_data = body.get("product_data", {})
    session_id   = body.get("session_id", "")
    target_langs = body.get("target_languages", ["en"])

    if not product_data:
        return jsonify({"error": "product_data is required"}), 400

    form_data = {
        "company_name":    body.get("company_name", "Algerian Exporter"),
        "product_sku":     (product_data.get("barcode") or product_data.get("sku")
                            or f"SKU-{uuid.uuid4().hex[:8].upper()}"),
        "product_name_fr": (product_data.get("product_name") or
                            product_data.get("nom_produit") or "Produit inconnu"),
        "target_languages": json.dumps(target_langs),
        "source_language":  "fr",
    }

    # Map remaining OCR fields to catalogue form fields
    field_map = {
        "composition":    "composition",
        "weight":         "net_weight",
        "storage":        "storage_conditions",
        "description":    "description_fr",
        "hs_code":        "hs_code",
        "brand":          "brand",
        "packaging":      "packaging_description",
        "regulatory_eu":  "regulatory_compliance_eu",
    }
    for src, dst in field_map.items():
        if src in product_data and dst not in form_data:
            form_data[dst] = str(product_data[src])

    try:
        resp = httpx.post(
            f"{CATALOGUE_ENGINE_URL}/api/v1/catalogue/generate",
            data=form_data,
            timeout=15.0,
        )
        resp.raise_for_status()
        result = resp.json()
        logger.info("ocr_forwarded job_id=%s session=%s",
                    result.get("job_id"), session_id)
        return jsonify({
            "status":     "forwarded",
            "job_id":     result.get("job_id"),
            "poll_url":   f"{CATALOGUE_ENGINE_URL}{result.get('poll_url', '')}",
            "session_id": session_id,
        })
    except httpx.ConnectError:
        return jsonify({
            "error": "Catalogue engine unreachable",
            "hint":  f"Start main.py on {CATALOGUE_ENGINE_URL}",
        }), 503
    except httpx.HTTPStatusError as e:
        return jsonify({
            "error":       "Catalogue engine error",
            "detail":      e.response.text,
            "status_code": e.response.status_code,
        }), 502
    except Exception as e:
        logger.error("forward_to_catalogue_failed: %s", e)
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    port  = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(debug=debug, port=port)
