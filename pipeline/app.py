"""
Flask application — AI Product Data Sheet Generator pipeline.

Routes
------
GET  /                  — main UI
POST /process           — run the full pipeline on uploaded images
POST /autofill          — bulk-fill all empty fields via Gemini (called after /process)
POST /suggest           — get an AI suggestion for a single missing field
POST /enrich            — generate description / key features / marketing
POST /export/json       — download the final JSON as a file
POST /export/pdf        — download the TDS as a PDF

Design notes
------------
- load_dotenv() is the VERY FIRST thing that runs, before any module that
  reads env vars (ai_structurer, enricher, …) is imported.  This guarantees
  that os.getenv("GEMINI_API_KEY") always returns the real value, not "".
- Uploaded image bytes are stored in a server-side session cache keyed by a
  short session_id that the frontend echoes back on /autofill and /suggest.
  This lets Gemini see the original label images on every AI call without the
  client re-uploading them each time.
"""

# ── load env vars FIRST — before any module that reads them ──────────────────
import io
import json
import logging
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv

# Use an explicit path so .env is always found next to app.py,
# regardless of what directory Flask is launched from.
# Plain load_dotenv() searches the CWD, which may be "/" or any other
# directory — causing os.getenv("GEMINI_API_KEY") to silently return "".
load_dotenv(Path(__file__).parent / ".env")

# ── stdlib / third-party ──────────────────────────────────────────────────────
from flask import Flask, jsonify, render_template, request, send_file

# ── project modules (imported AFTER load_dotenv) ─────────────────────────────
from modules.ai_structurer import (
    autofill_missing_fields,
    extract_ai_fields,
    suggest_missing_field,
)
from modules.enricher import enrich_fields
from modules.merger import merge_results
from modules.ocr import extract_text
from modules.pdf_generator import generate_pdf
from modules.regex_extractor import extract_regex_fields
from modules.rule_mapper import extract_rule_fields
from modules.text_cleaner import clean_text
from modules.validator import validate_and_score

try:
    from PIL import Image, UnidentifiedImageError
    _PIL_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False
    UnidentifiedImageError = Exception  # type: ignore[assignment,misc]

# ── app setup ─────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

_ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}

# In-process image cache: { session_id: [bytes, ...] }
# For production use a proper cache (Redis, disk, etc.)
_IMAGE_CACHE: dict[str, list[bytes]] = {}


# ── helpers ───────────────────────────────────────────────────────────────────

def _allowed(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in _ALLOWED_EXTENSIONS


def _validate_image(image_bytes: bytes) -> tuple[bool, str]:
    """Return (ok, message). Requires Pillow."""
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
    return render_template("index.html")


@app.route("/debug/gemini")
def debug_gemini():
    """
    Temporary diagnostic route.
    Open in browser: http://localhost:5000/debug/gemini
    Remove once the issue is resolved.
    """
    from google import genai
    from google.genai import types

    api_key     = os.environ.get("GEMINI_API_KEY", "")
    google_key  = os.environ.get("GOOGLE_API_KEY", "")
    model       = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash-lite")

    info = {
        "GEMINI_API_KEY_set":    bool(api_key),
        "GEMINI_API_KEY_length": len(api_key),
        "GEMINI_API_KEY_prefix": (api_key[:8] + "...") if api_key else "EMPTY",
        "GOOGLE_API_KEY_set":    bool(google_key),
        "GEMINI_MODEL":          model,
        "GOOGLE_APPLICATION_CREDENTIALS": os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "NOT SET"),
        "GOOGLE_CLOUD_PROJECT":           os.environ.get("GOOGLE_CLOUD_PROJECT", "NOT SET"),
    }

    try:
        client   = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=["Say the word OK and nothing else."],
            config=types.GenerateContentConfig(temperature=0.0),
        )
        info["gemini_call"]     = "SUCCESS"
        info["gemini_response"] = response.text.strip()
    except Exception as exc:
        info["gemini_call"]  = "FAILED"
        info["gemini_error"] = str(exc)

    return jsonify(info)


@app.route("/process", methods=["POST"])
def process():
    if "images" not in request.files:
        return jsonify({"error": "No 'images' field in request."}), 400

    files = request.files.getlist("images")
    files = [f for f in files if f.filename]

    if not files:
        return jsonify({"error": "No images provided."}), 400

    ocr_segments: list[str] = []
    valid_image_bytes: list[bytes] = []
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

        try:
            text = extract_text(image_bytes, filename=f.filename)
            ocr_segments.append(text)
            valid_image_bytes.append(image_bytes)
        except RuntimeError as exc:
            logger.warning("OCR failed for %s: %s", f.filename, exc)
            warnings.append(f"{f.filename}: OCR failed — check server logs.")

    if not ocr_segments:
        return jsonify({"error": "All images failed OCR.", "details": warnings}), 422

    raw_text     = "\n".join(ocr_segments)
    cleaned_text = clean_text(raw_text)

    regex_fields = extract_regex_fields(raw_text)
    rule_fields  = extract_rule_fields(cleaned_text)
    ai_fields    = extract_ai_fields(
        cleaned_text,
        regex_fields,
        rule_fields,
        image_bytes_list=valid_image_bytes,
    )

    merged    = merge_results(regex_fields, rule_fields, ai_fields)
    validated = validate_and_score(merged)

    # Store images in the server-side cache so /autofill and /suggest can use them
    session_id = str(uuid.uuid4())
    _IMAGE_CACHE[session_id] = valid_image_bytes
    logger.info("Cached %d image(s) under session_id=%s", len(valid_image_bytes), session_id)

    return jsonify({
        "ocr_text":   raw_text,
        "result":     validated,
        "warnings":   warnings,
        "session_id": session_id,   # ← frontend must echo this back on /autofill and /suggest
    })


# ── bulk auto-fill for all empty fields ──────────────────────────────────────

@app.route("/autofill", methods=["POST"])
def autofill():
    """
    After /process, the frontend calls this endpoint with the current result
    dict so Gemini can fill every remaining empty field in one go.

    Body (JSON):
    {
        "session_id":     "<uuid from /process>",
        "product_data":   { <current validated result> }
    }

    Response:
    {
        "suggestions": { "section.field": "value", ... }
    }
    """
    body         = request.get_json(silent=True) or {}
    session_id   = body.get("session_id", "")
    product_data = body.get("product_data", {})

    image_bytes_list = _get_cached_images(session_id)
    if not image_bytes_list:
        logger.warning("/autofill called with unknown or expired session_id=%s", session_id)

    suggestions = autofill_missing_fields(product_data, image_bytes_list)
    return jsonify({"suggestions": suggestions})


# ── single-field suggest (user-triggered regeneration) ───────────────────────

@app.route("/suggest", methods=["POST"])
def suggest():
    """
    Return an AI suggestion for a single field.

    Supports both JSON-only and multipart (with optional image re-upload).
    If a session_id is provided the server will reuse the cached images from
    the original /process call — no need for the client to re-upload them.

    Body (JSON):
    {
        "field":      "pricing.MOQ",
        "context":    "couscous export Algeria",
        "session_id": "<uuid from /process>"   ← optional but recommended
    }
    """
    if request.content_type and "multipart" in request.content_type:
        field      = (request.form.get("field") or "").strip()
        context    = (request.form.get("context") or "").strip()
        session_id = (request.form.get("session_id") or "").strip()
        # Freshly uploaded images (optional — overrides cache if provided)
        fresh_imgs = [f.read() for f in request.files.getlist("images") if f.filename]
    else:
        body       = request.get_json(silent=True) or {}
        field      = body.get("field", "").strip()
        context    = body.get("context", "").strip()
        session_id = body.get("session_id", "").strip()
        fresh_imgs = []

    if not field:
        return jsonify({"error": "'field' is required."}), 400

    # Prefer freshly uploaded images; fall back to session cache
    image_bytes_list = fresh_imgs or _get_cached_images(session_id)

    suggestion = suggest_missing_field(field, context, image_bytes_list)
    return jsonify({"suggestion": suggestion})


# ── enrich ────────────────────────────────────────────────────────────────────

@app.route("/enrich", methods=["POST"])
def enrich():
    """
    Generate description, key_features, and marketing text for the product.
    Body: { "product_data": { ... } }
    """
    body         = request.get_json(silent=True) or {}
    product_data = body.get("product_data", {})
    enriched     = enrich_fields(product_data)
    return jsonify(enriched)


# ── export ────────────────────────────────────────────────────────────────────

@app.route("/export/json", methods=["POST"])
def export_json():
    """Return the product_data dict as a downloadable JSON file."""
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
    """Return the TDS as a downloadable PDF file."""
    body         = request.get_json(silent=True) or {}
    product_data = body.get("product_data", {})
    pdf_bytes    = generate_pdf(product_data)
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name="product_tds.pdf",
    )


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port  = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(debug=debug, port=port)