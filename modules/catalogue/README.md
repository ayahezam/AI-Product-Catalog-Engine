# ExportConnect — B2B Catalogue Generation Module

A production-grade PDF generation module that transforms Algerian exporter-provided data into professional, compliance-verified B2B product catalogues. Built to connect 1,800 Algerian exporters with international buyers by producing export-ready product sheets in PDF format — with automated compliance scoring, certification verification, and market-gap analysis.

---

## Prerequisites

| Requirement | Version |
|---|---|
| Python | 3.11+ |
| Redis | 6.0+ (for Celery task queue) |
| PostgreSQL | 14+ (production) *or* SQLite (development) |
| GTK3 Runtime | Required for WeasyPrint PDF rendering on Windows |

### Windows-specific: GTK3 Installation

WeasyPrint requires GTK3/Pango system libraries for PDF rendering:

1. **Install MSYS2** from [msys2.org](https://www.msys2.org/)
2. Open MSYS2 terminal and run:
   ```bash
   pacman -Syuu
   pacman -S mingw-w64-x86_64-gtk3
   ```
3. Set the `WEASYPRINT_DLL_DIRECTORIES` environment variable:
   ```
   set WEASYPRINT_DLL_DIRECTORIES=C:\msys64\mingw64\bin
   ```

Alternatively, install the [GTK3 Runtime Installer](https://github.com/tschoonj/GTK-for-Windows-Runtime-Environment-Installer/releases) and add its `bin` folder to your system PATH.

---

## Setup (6 steps)

### 1. Clone & create virtual environment

```bash
cd catalogue_module
python -m venv venv

# Windows
.\venv\Scripts\activate

# Linux/macOS
source venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set a random `SECRET_KEY`:

```
SECRET_KEY=your-random-secret-key-here-minimum-32-chars
```

### 4. Apply database migrations

```bash
alembic upgrade head
```

### 5. Start Celery worker (separate terminal)

```bash
celery -A tasks.celery_app worker --loglevel=info --pool=solo
```

> **Note:** `--pool=solo` is required on Windows. On Linux, omit this flag.

### 6. Start the FastAPI server

```bash
uvicorn main:app --reload
```

Open [http://localhost:8000](http://localhost:8000) to access the catalogue generation form.

---

## API Usage

### Generate a catalogue

```bash
curl -X POST http://localhost:8000/api/v1/generate \
  -F "company_name=Huileries du Tell" \
  -F "product_name_fr=Huile d'Olive Extra Vierge" \
  -F "product_sku=HVOO-EH-500" \
  -F "hs_code=1509.10" \
  -F "target_markets=[\"EU\",\"Gulf\"]" \
  -F "target_languages=[\"FR\",\"EN\"]"
```

Response (HTTP 202):
```json
{
  "job_id": "abc123-...",
  "status": "queued",
  "poll_url": "/api/v1/jobs/abc123-..."
}
```

### Poll job status

```bash
curl http://localhost:8000/api/v1/jobs/{job_id}
```

Response:
```json
{
  "job_id": "abc123-...",
  "status": "completed",
  "progress": 100,
  "current_step": "Completed",
  "download_url": "/api/v1/jobs/abc123-.../download"
}
```

### Download the PDF

```bash
curl -O http://localhost:8000/api/v1/jobs/{job_id}/download
```

### Validate a product (human gate)

```bash
curl -X POST http://localhost:8000/api/v1/products/{product_id}/validate \
  -H "Content-Type: application/json" \
  -d '{"validated_by": "Quality Manager", "notes": "Approved for distribution"}'
```

### Health check

```bash
curl http://localhost:8000/api/v1/health
```

---

## Switching to Production

| Setting | Development | Production |
|---|---|---|
| `DATABASE_URL` | `sqlite+aiosqlite:///./catalogue.db` | `postgresql+asyncpg://user:pass@host:5432/exportconnect` |
| `REDIS_URL` | `redis://localhost:6379/0` | `redis://redis-host:6379/0` |
| `DEBUG` | `true` | `false` |
| `STRICT_VALIDATION_MODE` | `false` | `true` |
| `SECRET_KEY` | dev key | Strong random 64+ char key |

In production with `STRICT_VALIDATION_MODE=true`, PDFs cannot be downloaded until a human validates the product via `POST /api/v1/products/{id}/validate`.

---

## Architecture Decision Log

| Tool | Rationale |
|---|---|
| **FastAPI** | Async-native framework with automatic OpenAPI docs, ideal for file upload handling and long-poll endpoints |
| **Pydantic v2** | Fastest Python validation library; native integration with FastAPI for request/response schemas |
| **SQLAlchemy 2.0 async** | Industry-standard ORM with async support via asyncpg/aiosqlite, enabling non-blocking DB operations |
| **PostgreSQL / aiosqlite** | Production-grade RDBMS with dev-friendly SQLite toggle via a single env var change |
| **Alembic** | The de-facto migration tool for SQLAlchemy, enabling version-controlled schema changes |
| **Celery + Redis** | Battle-tested distributed task queue ensuring PDF generation never blocks HTTP handlers |
| **WeasyPrint + Jinja2** | WeasyPrint produces pixel-perfect PDF from HTML/CSS; Jinja2 provides powerful templating with inheritance |
| **pypdf** | Lightweight PDF text extraction for certification document verification without heavy dependencies |
| **Pillow** | Standard image library for basic format validation of uploaded product photos |
| **httpx** | Modern async HTTP client compatible with FastAPI's async architecture |
| **structlog** | Structured JSON logging enabling machine-parseable log entries for production monitoring |
| **pydantic-settings** | Type-safe configuration management with .env file support and validation |

---

## Project Structure

```
catalogue_module/
├── main.py                          # FastAPI entry point
├── config.py                        # Settings via pydantic-settings
├── database.py                      # Async SQLAlchemy engine
├── models/                          # ORM models (Company, Product, GenerationJob)
├── schemas/                         # Pydantic v2 request/response schemas
├── services/
│   ├── assembler.py                 # Merges all data for templates
│   ├── compliance/                  # Compliance engine + cert verifier
│   └── pdf/                         # WeasyPrint generator + templates + CSS
├── tasks/                           # Celery app + generation task
├── api/                             # FastAPI routes + dependencies
├── templates/form.html              # Frontend generation form
├── static/                          # Static assets
├── tests/                           # pytest test suite
├── alembic/                         # Database migrations
└── uploads/ & outputs/              # Runtime directories
```

---

## Running Tests

```bash
# All tests
python -m pytest tests/ -v

# Compliance tests only
python -m pytest tests/test_compliance.py -v

# PDF template tests (no GTK required)
python -m pytest tests/test_pdf_generation.py -v -k "not pdf_generated"
```

---

## License

Internal module — ExportConnect Platform.
