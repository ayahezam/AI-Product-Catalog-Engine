# AI Product Data Sheet Generator — Pipeline

End-to-end pipeline that takes product images, runs them through
OCR → text cleaning → regex extraction → rule-based mapping →
Gemini AI gap-fill → merge → validation → export (JSON + PDF).

## Quick start

```bash
cd pipeline
cp .env.example .env          # fill in your API keys
pip install -r requirements.txt
python app.py
```

Open **http://localhost:5000** in your browser.

## API keys

| Variable | Where to get it |
|---|---|
| `GEMINI_API_KEY` | https://aistudio.google.com/app/apikey |
| `OCR_API_KEY` | https://ocr.space/ocrapi (free tier available) |

## Pipeline stages

| Stage | Module | Description |
|---|---|---|
| 1 Image input | `app.py` | Upload endpoint, multi-image, JPG/PNG validation, min 200 × 200 px |
| 2 OCR | `modules/ocr.py` | OCR.space Engine 2, overlay-based line reconstruction |
| 3 Text cleaning | `modules/text_cleaner.py` | NFKD normalisation, control-char removal, whitespace collapse |
| 4 Regex extraction | `modules/regex_extractor.py` | Weight, email, HS code, dates, dimensions, phone, percentages |
| 5 Rule-based mapping | `modules/rule_mapper.py` | Keyword rules for ingredients, origin, storage, brand, certifications |
| 6 AI structuring | `modules/ai_structurer.py` | Gemini forced-JSON output fills gaps regex/rules missed |
| 7 Result merge | `modules/merger.py` | Priority: regex (0.95+) > rules (0.75–0.85) > AI (0.70) |
| 8 Validation | `modules/validator.py` | Confidence scores 0–1, missing-field detection |
| 9 AI enrichment | `modules/enricher.py` | Description, key features, marketing text; per-field suggest |
| 10 PDF export | `modules/pdf_generator.py` | ReportLab TDS-style PDF |

## REST endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Main UI |
| `POST` | `/process` | Run full pipeline on uploaded images |
| `POST` | `/suggest` | AI suggestion for a single field |
| `POST` | `/enrich` | Generate description / key features / marketing |
| `POST` | `/export/json` | Download final structured JSON |
| `POST` | `/export/pdf` | Download TDS PDF |

## Output JSON schema

```json
{
  "general_info":    { "product_name","brand","origin","hs_code","certifications" },
  "technical_specs": { "ingredients","net_weight","dimensions","storage_conditions" },
  "logistics":       { "packaging","units_per_carton","units_per_pallet" },
  "pricing":         { "price","currency","incoterms","MOQ" },
  "description":     { "text","key_features","marketing","ai_generated" },
  "contacts":        { "email" },
  "metadata":        { "confidence_score","missing_fields","sources","overall_confidence","ai_fields" }
}
```
