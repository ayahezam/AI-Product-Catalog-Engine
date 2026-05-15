# AI Product Catalog Engine

Transforms Algerian exporter product data into professional, compliance-verified B2B product catalogues in PDF format. Powered by OCR, AI structuring (Gemini), RAG knowledge base, and async PDF generation.

## Architecture

Two main components that can run together or independently:

| Component | Port | Description | Stack |
|-----------|------|-------------|-------|
| **Catalogue Engine** | `8000` | Full B2B catalogue generation with compliance checks, vision analysis, translations, PDF output | FastAPI + Celery + WeasyPrint |
| **OCR Pipeline** | `5000` | Standalone OCR-based product info extraction from images | Flask + OCR.space/Tesseract/PaddleOCR + Gemini |

```
User Images → OCR Pipeline (:5000) → Structured JSON → Catalogue Engine (:8000) → PDF Catalogue
```

## Prerequisites

| Requirement | Version | Install |
|------------|---------|---------|
| Python | 3.11+ | `sudo apt install python3.12` |
| Tesseract OCR | 5.x | **`sudo apt install tesseract-ocr tesseract-ocr-fra`** ← critical |
| Redis | 6.0+ | `sudo apt install redis-server` |
| GTK3 / Pango | system | `sudo apt install libpango-1.0-0 libgdk-pixbuf2.0-0` (for WeasyPrint) |

## Quick Start

### 1. Activate virtual environment

```bash
# You already created this — just activate it:
source venv/bin/activate
```

### 2. Install system dependencies (critical!)

**Image extraction WILL fail without these:**

```bash
# Tesseract OCR binary (required by pytesseract)
sudo apt install tesseract-ocr tesseract-ocr-fra

# GTK3 for WeasyPrint PDF generation
sudo apt install libpango-1.0-0 libgdk-pixbuf2.0-0 libcairo2

# Redis for Celery task queue (optional for first run)
sudo apt install redis-server
```

### 3. Configure environment files

```bash
# For the Catalogue Engine:
cp modules/catalogue/.env.example .env
# Edit .env — at minimum set:
#   SECRET_KEY=some-random-string-at-least-32-chars
#   GEMINI_API_KEY=your-key-here

# For the OCR Pipeline:
cp pipeline/.env.example pipeline/.env
# Edit pipeline/.env — set:
#   GEMINI_API_KEY=your-key-here
#   OCR_API_KEY=your-key-from-https://ocr.space
```

### 4. Initialize the database

```bash
cd modules/catalogue
alembic upgrade head
cd ../..
```

### 5. Run it

**Option A — Catalogue Engine only (port 8000):**

```bash
source venv/bin/activate
uvicorn main:app --reload --port 8000
```

Open http://localhost:8000

**Option B — OCR Pipeline only (port 5000):**

```bash
source venv/bin/activate
cd pipeline
python app.py
```

Open http://localhost:5000

**Option C — Both (for full end-to-end):**

```bash
# Terminal 1: Redis
sudo service redis-server start

# Terminal 2: Celery worker
source venv/bin/activate
celery -A core.tasks.celery_app worker --loglevel=info

# Terminal 3: Catalogue Engine
source venv/bin/activate
uvicorn main:app --reload --port 8000

# Terminal 4: OCR Pipeline
source venv/bin/activate
cd pipeline && python app.py
```

## ⚠️ Image Info Extraction — Troubleshooting

Your teammate's issue is likely one of these:

### 1. Tesseract not installed (most common)
The `pytesseract` Python package is installed, but the **system binary** `tesseract` is missing. OCR falls back through the chain and may fail completely.

**Fix:** `sudo apt install tesseract-ocr tesseract-ocr-fra`

### 2. Missing API keys for pipeline OCR
The OCR pipeline uses three engines in priority order:
1. **OCRSpace API** — requires `OCR_API_KEY` in `pipeline/.env`
2. **Tesseract** (local) — requires system install (see above)
3. **PaddleOCR** (local) — downloads ~200MB model on first run

If OCRSpace fails (no key) AND Tesseract is not installed AND PaddleOCR model hasn't downloaded yet → **OCR returns empty text**.

**Fix:** Copy and fill `pipeline/.env.example` → `pipeline/.env`

### 3. Missing Gemini API key for AI structuring
After OCR, the pipeline sends images + text to Gemini to fill missing fields. If `GEMINI_API_KEY` is not set in `pipeline/.env`, the AI structuring step returns empty.

**Fix:** Set `GEMINI_API_KEY` in `pipeline/.env`

### 4. Image validation fails
Uploaded images must:
- Be JPG or PNG format
- Be at least 200×200 pixels
- Be under 16 MB

### 5. OCRSpace API returning empty
The `_build_text_from_overlay()` method in `ocr_engine.py` reconstructs text from OCRSpace's overlay response. If the overlay structure differs from expected (e.g., API change), the text extraction returns empty.

**Diagnosis:** After running the pipeline, check the OCR preview panel. If it shows "Raw OCR text will appear here" but no text, OCR failed.

### 6. PaddleOCR model download
On first use, PaddleOCR attempts to download detection/recognition models. This can time out on slow connections.

**Fix:** Run a quick test: `python -c "from paddleocr import PaddleOCR; PaddleOCR(lang='en')"` — this pre-downloads the models.

### Debug endpoint (pipeline)

```bash
# Check your API keys are being read correctly:
curl http://localhost:5000/debug/env
```

## Project Structure

```
AI-Product-Catalog-Engine/
├── main.py                          # FastAPI entry point (port 8000)
├── config.py                        # pydantic-settings configuration
├── database.py                      # Async SQLAlchemy engine
├── requirements.txt                 # Root dependencies
├── .env                             # Root environment config
│
├── pipeline/                        # Standalone OCR-to-PDF pipeline (port 5000)
│   ├── app.py                       # Flask application
│   ├── .env                         # Pipeline-specific keys (OCR, Gemini)
│   ├── modules/
│   │   ├── ocr.py                   # OCR pipeline orchestrator
│   │   ├── ocr_engine.py            # OCRSpace / Tesseract / PaddleOCR engines
│   │   ├── preprocessing.py         # Image quality + enhancement (OpenCV)
│   │   ├── text_cleaner.py          # Unicode normalisation
│   │   ├── regex_extractor.py       # Weight, email, HS code, etc.
│   │   ├── rule_mapper.py           # Keyword-based rules
│   │   ├── ai_structurer.py         # Gemini vision for missing fields
│   │   ├── enricher.py              # Gemini description/key features
│   │   ├── merger.py                # Confidence-based merge
│   │   ├── validator.py             # Domain + cross-field validation
│   │   └── pdf_generator.py         # ReportLab PDF export
│   ├── templates/index.html         # Upload UI
│   └── static/                      # CSS + JS frontend assets
│
├── modules/
│   ├── catalogue/                   # B2B catalogue generation module
│   │   ├── main.py                  # Module-level FastAPI app
│   │   ├── api/routes/
│   │   │   ├── generation.py        # POST /generate, GET /jobs/{id}
│   │   │   ├── products.py          # CRUD + bulk import
│   │   │   └── health.py            # Health check
│   │   ├── services/
│   │   │   ├── ai/
│   │   │   │   ├── vision_engine.py # Photo quality analysis (Gemini/OpenAI)
│   │   │   │   ├── nlp_engine.py    # Description, benefits, HS code
│   │   │   │   └── image_generator.py # AI image generation
│   │   │   ├── compliance/          # Regulatory compliance engine
│   │   │   └── pdf/                 # WeasyPrint PDF generation
│   │   ├── tasks/
│   │   │   ├── pipeline.py          # Core generation pipeline
│   │   │   ├── generation_task.py   # Celery task
│   │   │   └── inline_runner.py     # Async inline fallback
│   │   ├── models/                  # SQLAlchemy ORM models
│   │   ├── schemas/                 # Pydantic request/response
│   │   ├── templates/               # Jinja2 PDF templates
│   │   ├── knowledge_base/          # ChromaDB vector store
│   │   └── alembic/                 # Database migrations
│   └── nlp/                         # Translation services
│
├── core/tasks/                      # Shared Celery app
├── frontend/form.html               # HTML form UI
└── tests/                           # Integration tests
```

## API Endpoints

### OCR Pipeline (port 5000)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Pipeline frontend UI |
| `POST` | `/process` | Upload images → OCR → extract → structured JSON |
| `GET` | `/debug/env` | Check API key configuration |
| `POST` | `/enrich` | Generate AI description/marketing |
| `POST` | `/export/json` | Download JSON |
| `POST` | `/export/pdf` | Download PDF |

### Catalogue Engine (port 8000)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Catalogue generation form |
| `POST` | `/api/v1/catalogue/generate` | Queue catalogue generation |
| `GET` | `/api/v1/catalogue/jobs/{id}` | Poll job progress |
| `GET` | `/api/v1/catalogue/jobs/{id}/download` | Download PDF |
| `POST` | `/api/v1/catalogue/products/{id}/validate` | Human validation gate |
| `GET` | `/api/v1/nlp/translate/raw` | Translate OCR raw text |
| `GET` | `/api/v1/nlp/translate/dict` | Translate structured JSON |

## Configuration

### Required (in root `.env`)

| Variable | Description |
|----------|-------------|
| `SECRET_KEY` | Random string, min 32 chars |
| `DATABASE_URL` | `sqlite+aiosqlite:///./catalogue.db` (dev) |
| `REDIS_URL` | `redis://localhost:6379/0` |

### Required for image extraction (in `pipeline/.env`)

| Variable | Description | Where to get it |
|----------|-------------|-----------------|
| `GEMINI_API_KEY` | Google Gemini for vision | https://aistudio.google.com |
| `OCR_API_KEY` | OCR.space for cloud OCR | https://ocr.space |

### Testing the image extraction

```bash
# First, activate venv and start the pipeline:
source venv/bin/activate
cd pipeline
python app.py

# In another terminal, test with an image:
curl -X POST http://localhost:5000/process \
  -F "images=@/path/to/product-label.jpg"

# Check if your API keys are set correctly:
curl http://localhost:5000/debug/env
```

## Running Tests

```bash
source venv/bin/activate

# Catalogue module
cd modules/catalogue && python -m pytest tests/ -v

# Integration tests
cd /path/to/project && python -m pytest tests/ -v
```

## License

Internal — ExportConnect Platform.
