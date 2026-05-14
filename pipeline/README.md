# DEPRECATED — Extraction Logic Moved to `modules/vision/`

This directory (`pipeline/`) contained the Flask-based extraction server.

**It has been superseded.** All logic has been migrated to:

- **Services:** `modules/vision/services/` — all pipeline modules (OCR, AI structuring, merger, validator, etc.)
- **API routes:** `modules/vision/api/routes.py` — FastAPI routes replacing Flask routes
- **Config:** Keys formerly in `pipeline/.env` are now in the root `.env` (`GEMINI_OCR_API_KEY`, `OCR_API_KEY`)

## Route mapping

| Old Flask route (port 5000)   | New FastAPI route (port 8000)          |
|-------------------------------|----------------------------------------|
| `POST /process`               | `POST /api/v1/vision/process`          |
| `POST /analyze-quality`       | `POST /api/v1/vision/analyze-quality`  |
| `POST /autofill`              | `POST /api/v1/vision/autofill`         |
| `POST /enrich`                | `POST /api/v1/vision/enrich`           |
| `GET  /debug/env`             | `GET  /api/v1/vision/debug/env`        |
| `POST /export/json`           | *(handled by frontend download)*       |
| `POST /export/pdf`            | *(catalogue module handles PDF)*       |
| `POST /forward-to-catalogue`  | *(frontend calls catalogue directly)*  |

## Do not delete yet

This directory is kept as a rollback reference. Once the unified backend
is confirmed stable in production, `pipeline/` can be removed entirely.
