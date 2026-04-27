"""
Flask application — AI Product Data Sheet Generator pipeline.

Routes
------
GET  /                  — main UI
POST /process           — run the full pipeline on uploaded images
POST /suggest           — get an AI suggestion for a single missing field
POST /enrich            — generate description / key features / marketing
POST /export/json       — download the final JSON as a file
POST /export/pdf        — download the TDS as a PDF
"""
import io
import json
import logging
import os

from dotenv import load_dotenv

load_dotenv()  # load .env before importing modules that read env vars

from flask import Flask, jsonify, render_template, request, send_file  # noqa: E402

from modules.ai_structurer import extract_ai_fields  # noqa: E402
from modules.enricher import enrich_fields, suggest_field  # noqa: E402
from modules.merger import merge_results  # noqa: E402
from modules.ocr import extract_text  # noqa: E402
from modules.pdf_generator import generate_pdf  # noqa: E402
from modules.regex_extractor import extract_regex_fields  # noqa: E402
from modules.rule_mapper import extract_rule_fields  # noqa: E402
from modules.text_cleaner import clean_text  # noqa: E402
from modules.validator import validate_and_score  # noqa: E402

try:
    from PIL import Image, UnidentifiedImageError
    _PIL_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False
    UnidentifiedImageError = Exception  # type: ignore[assignment,misc]

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

_ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}


# ── helpers ───────────────────────────────────────────────────────────────────

def _allowed(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in _ALLOWED_EXTENSIONS


def _validate_image(image_bytes: bytes) -> tuple[bool, str]:
    """Return (ok, message).  Requires Pillow."""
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


# ── routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/process", methods=["POST"])
def process():
    """
    Accept one or more uploaded images, run the full pipeline, and return JSON.
    Expected form field: 'images' (multiple files allowed).
    """
    if "images" not in request.files:
        return jsonify({"error": "No 'images' field in request."}), 400

    files = request.files.getlist("images")
    files = [f for f in files if f.filename]

    if not files:
        return jsonify({"error": "No images provided."}), 400

    ocr_segments: list[str] = []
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
        except RuntimeError as exc:
            logger.warning("OCR failed for %s: %s", f.filename, exc)
            warnings.append(f"{f.filename}: OCR failed — check server logs for details.")

    if not ocr_segments:
        return jsonify({"error": "All images failed OCR.", "details": warnings}), 422

    # ── Pipeline ──────────────────────────────────────────────────────────────
    raw_text = "\n".join(ocr_segments)
    cleaned_text = clean_text(raw_text)

    # Regex works best on original casing; rules/AI receive cleaned text
    regex_fields = extract_regex_fields(raw_text)
    rule_fields = extract_rule_fields(cleaned_text)
    ai_fields = extract_ai_fields(cleaned_text, regex_fields, rule_fields)

    merged = merge_results(regex_fields, rule_fields, ai_fields)
    validated = validate_and_score(merged)
    # ─────────────────────────────────────────────────────────────────────────

    return jsonify({
        "ocr_text": raw_text,
        "result": validated,
        "warnings": warnings,
    })


@app.route("/suggest", methods=["POST"])
def suggest():
    """
    Return an AI suggestion for a single field.
    Body: { "field": "pricing.MOQ", "context": "couscous export" }
    """
    body = request.get_json(silent=True) or {}
    field = body.get("field", "").strip()
    context = body.get("context", "").strip()

    if not field:
        return jsonify({"error": "'field' is required."}), 400

    return jsonify({"suggestion": suggest_field(field, context)})


@app.route("/enrich", methods=["POST"])
def enrich():
    """
    Generate description, key_features, and marketing text for the product.
    Body: { "product_data": { ... } }
    """
    body = request.get_json(silent=True) or {}
    product_data = body.get("product_data", {})
    enriched = enrich_fields(product_data)
    return jsonify(enriched)


@app.route("/export/json", methods=["POST"])
def export_json():
    """Return the product_data dict as a downloadable JSON file."""
    body = request.get_json(silent=True) or {}
    product_data = body.get("product_data", {})
    payload = json.dumps(product_data, indent=2, ensure_ascii=False)
    return app.response_class(
        response=payload,
        status=200,
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=product_data.json"},
    )


@app.route("/export/pdf", methods=["POST"])
def export_pdf():
    """Return the TDS as a downloadable PDF file."""
    body = request.get_json(silent=True) or {}
    product_data = body.get("product_data", {})
    pdf_bytes = generate_pdf(product_data)
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name="product_tds.pdf",
    )


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(debug=debug, port=port)
