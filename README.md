# AI Product Catalog Engine

Transforms Algerian exporter product data into professional, compliance-verified B2B product catalogues in PDF format. Powered by OCR, AI structuring (Gemini), RAG knowledge base, and async PDF generation.

## Architecture

| Component | Port | Description |
|-----------|------|-------------|
| **Catalogue Engine** | `8000` | Full B2B catalogue generation: extraction, compliance checks, vision analysis, translations, PDF output |

```
User → Upload Images + Fill Form → /api/v1/catalogue/extract (OCR + regex + rules + AI)
                                     → /api/v1/catalogue/generate (AI descriptions, PDF)
```

The extraction pipeline (OCR → regex → rules → Gemini AI → merge → validate) runs inside the catalogue engine itself. No separate OCR service needed.

## Prerequisites

| Requirement | Version | Install |
|------------|---------|---------|
| Python | 3.11+ | `sudo apt install python3.12 python3.12-venv` |
| Redis | 6.0+ | `sudo apt install redis-server` (optional — Celery falls back to inline execution) |

For WeasyPrint PDF generation:
```bash
sudo apt install libpango-1.0-0 libgdk-pixbuf2.0-0 libcairo2
```

## Quick Start

### 1. Create & activate virtual environment
```bash
python3 -m venv venv
source venv/bin/activate
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure environment
```bash
cp modules/catalogue/.env.example .env
```
Edit `.env` — at minimum set:
```
GEMINI_API_KEY=your-key-here       # https://aistudio.google.com
OCR_API_KEY=your-key-here          # https://ocr.space
SECRET_KEY=some-random-32-char-string
```

### 4. Initialize the database
```bash
cd modules/catalogue
alembic upgrade head
cd ../..
```

### 5. Run it
```bash
source venv/bin/activate
uvicorn main:app --reload --port 8000
```

Open http://localhost:8000

## API Endpoints (port 8000)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Main catalogue form UI |
| `POST` | `/api/v1/catalogue/extract` | Upload images → OCR → regex → rules → AI → structured fields |
| `POST` | `/api/v1/catalogue/generate` | Queue full catalogue PDF generation |
| `GET` | `/api/v1/catalogue/jobs/{id}` | Poll generation progress |
| `GET` | `/api/v1/catalogue/jobs/{id}/download` | Download generated PDF |
| `POST` | `/api/v1/catalogue/products/{id}/validate` | Human validation gate |
| `POST` | `/api/v1/catalogue/jobs/{job_id}/retranslate-field` | Regenerate a single field translation |

### Extraction endpoint response

The `/extract` endpoint returns per-field `{value, confidence, source}`:
- **confidence**: 0.0–1.0
- **source**: `"regex"` (deterministic patterns), `"rules"` (keyword heuristics), or `"ai"` (Gemini vision)

## Configuration (root `.env`)

| Variable | Required | Description |
|----------|----------|-------------|
| `SECRET_KEY` | Yes | Random string, min 32 chars |
| `DATABASE_URL` | Yes | `sqlite+aiosqlite:///./catalogue.db` (dev) |
| `GEMINI_API_KEY` | Yes | Google Gemini for extraction + generation |
| `OCR_API_KEY` | Yes | OCR.space for cloud OCR |
| `GEMINI_MODEL` | No | Default: `gemini-3.1-flash-lite-preview` |
| `REDIS_URL` | No | `redis://localhost:6379/0` — Celery falls back inline if Redis unavailable |

## Known dependency pins

These version pins in `requirements.txt` resolve compatibility issues:

- `chromadb==1.5.0` — 1.5.9+ pulls opentelemetry-exporter-otlp-proto-grpc==1.41.1 which upgrades semconv to 0.62b1, incompatible with mistralai
- `uvicorn[standard]==0.46.0` — 0.47.0 removed `ssl_context_factory` from Config
- `tokenizers~=0.22.2` — 0.23.1 broke transformers' requirement of `<=0.23.0`

## Project Structure

```
main.py                                  # FastAPI entry point
config.py                                # pydantic-settings configuration
requirements.txt                         # Single unified requirements
.env                                     # Root environment config

modules/
├── catalogue/                           # Core catalogue engine
│   ├── api/routes/
│   │   ├── generation.py                # POST /generate, GET /jobs/{id}
│   │   ├── extraction.py                # POST /extract (OCR → AI pipeline)
│   │   ├── products.py                  # CRUD + bulk import
│   │   ├── patch.py                     # Retranslate + language change
│   │   └── health.py                    # Health check
│   ├── services/
│   │   ├── extraction/                  # Image-to-fields pipeline
│   │   │   ├── ocr_engine.py            # OCR.space / Tesseract / PaddleOCR
│   │   │   ├── preprocessing.py         # Image quality + enhancement
│   │   │   ├── ocr.py                   # Pipeline orchestrator
│   │   │   ├── text_cleaner.py          # Unicode normalisation
│   │   │   ├── regex_extractor.py       # Weight, email, HS code, price, SKU
│   │   │   ├── rule_mapper.py           # Keyword-based extraction
│   │   │   ├── ai_structurer.py         # Gemini vision for missing fields
│   │   │   ├── merger.py                # Confidence-based merge
│   │   │   └── validator.py             # Domain + cross-field validation
│   │   ├── ai/
│   │   │   ├── vision_engine.py         # Photo quality analysis (Gemini)
│   │   │   ├── nlp_engine.py            # Descriptions, benefits, HS code
│   │   │   └── image_generator.py       # AI image generation
│   │   ├── compliance/                  # Regulatory compliance engine
│   │   └── pdf/                         # WeasyPrint PDF generation
│   ├── tasks/
│   │   ├── pipeline.py                  # Core generation pipeline
│   │   ├── generation_task.py           # Celery task
│   │   └── inline_runner.py             # Async inline fallback
│   ├── models/                          # SQLAlchemy ORM models
│   ├── schemas/                         # Pydantic schemas
│   ├── templates/                       # Jinja2 PDF templates
│   ├── knowledge_base/                  # ChromaDB vector store
│   └── alembic/                         # Database migrations
├── nlp/                                 # Translation services
└── vision/                              # Vision analysis routes

frontend/form.html                       # Main HTML form UI (also in templates/)
pipeline/                                # Legacy standalone OCR pipeline (deprecated)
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
