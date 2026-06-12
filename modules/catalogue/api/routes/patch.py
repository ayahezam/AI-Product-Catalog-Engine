"""
ExportConnect — Inline Field Patch API.

Allows updating a single field on a completed catalogue job and
re-rendering only the PDF — without re-running AI or compliance.

Endpoints:
  PATCH /api/v1/catalogue/jobs/{job_id}/patch-field
  GET   /api/v1/catalogue/jobs/{job_id}/fields
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from modules.catalogue.api.dependencies import get_db_session, get_app_settings
from config import Settings
from modules.catalogue.models.product import Product
from modules.catalogue.models.company import Company
from modules.catalogue.models.generation_job import GenerationJob

logger = structlog.get_logger(__name__)

router = APIRouter(tags=["Patch"])


# ── Models ───────────────────────────────────────────────────────────────────

class FieldPatchRequest(BaseModel):
    """
    Request to patch a single field in a completed catalogue.

    field_name:  the product or assembled_data field key to update
                 (e.g. "description_en", "storage_conditions", "hs_code")
    new_value:   the replacement value (string, list, or dict)
    note:        optional human note stored alongside the change for audit trail
    regenerate_languages: if True, also re-render multilingual PDFs for this patch
    """
    field_name: str
    new_value: object  # str | list | dict
    note: Optional[str] = None
    regenerate_languages: bool = False


class FieldPatchResponse(BaseModel):
    note: Optional[str] = None


class RetranslateFieldRequest(BaseModel):
    field_name: str
    language: str


class ChangeLanguageRequest(BaseModel):
    language: str


# ── Allowed patchable fields (safety whitelist) ───────────────────────────────

_PATCHABLE_PRODUCT_FIELDS = {
    # Descriptions
    "description_fr", "description_en",
    "commercial_description_en",
    "buyer_benefits_fr", "buyer_benefits_en",
    "export_arguments_fr", "export_arguments_en",
    "esg_statement_fr", "esg_statement_en",
    # Technical
    "composition", "storage_conditions", "shelf_life",
    "applicable_norms", "quality_norms",
    "regulatory_compliance_eu", "regulatory_compliance_usa",
    "regulatory_compliance_other", "tests_performed",
    # Logistics
    "packaging_description", "packaging_type",
    "units_per_carton", "cartons_per_pallet",
    "incoterms_available", "departure_ports",
    # Production
    "monthly_capacity", "moq", "lead_time_days", "volume_flexibility",
    # Commercial
    "payment_conditions", "volume_discounts", "price_indicative",
    # ESG
    "raw_material_origin", "batch_traceability",
    "environmental_impact", "social_commitments",
    # Basic info
    "product_name_en", "product_name_fr", "hs_code", "brand",
    # Contacts
    "commercial_contact_name", "commercial_contact_email",
    "commercial_contact_phone", "quality_contact_name", "quality_contact_email",
    # Company
    "company_tagline", "company_history", "company_main_activity",
    "company_quality_vision", "company_esg_commitments",
}


# ── Helper: re-render PDF from assembled_data ─────────────────────────────────

async def _regenerate_pdf(
    job: GenerationJob,
    product_dict: dict,
    company_dict: dict,
    patch_field: str,
    patch_value,
    settings: Settings,
) -> tuple[str, dict[str, str]]:
    """
    Re-assembles the data (with one field overridden), re-renders PDF.
    Returns (main_pdf_path, {lang: path, ...})
    """
    from modules.catalogue.services.assembler import assemble_product_sheet_data
    from modules.catalogue.services.compliance.engine import run_compliance_check
    from modules.catalogue.services.pdf.generator import generate_full_catalogue_pdf
    from modules.catalogue.tasks.pipeline import _ObjFromDict

    product_obj = _ObjFromDict(product_dict)
    company_obj = _ObjFromDict(company_dict)

    # Apply the patch directly on the product dict before assembling
    if patch_field.startswith("company_"):
        bare = patch_field[len("company_"):]
        company_dict[bare] = patch_value
        company_obj = _ObjFromDict(company_dict)
    else:
        product_dict[patch_field] = patch_value
        product_obj = _ObjFromDict(product_dict)

    # Light compliance re-check (fast, no AI re-run)
    target_markets = product_dict.get("target_markets") or []
    certifications = product_dict.get("certifications") or []
    compliance_result = await run_compliance_check(
        product_data=product_dict,
        target_markets=target_markets,
        certifications=certifications,
    )

    assembled_data = assemble_product_sheet_data(
        product=product_obj,
        company=company_obj,
        compliance_result=compliance_result,
        ai_context=None,   # no AI re-run
    )

    # Apply patch directly to assembled_data too (handles flattened keys)
    assembled_data[patch_field] = patch_value

    # Determine output path
    company_id = product_dict.get("company_id", "unknown")
    product_id = product_dict.get("id", "unknown")
    output_dir = Path(settings.OUTPUT_DIR) / str(company_id)
    output_dir.mkdir(parents=True, exist_ok=True)

    pdf_bytes = await generate_full_catalogue_pdf(
        company_data={k: v for k, v in assembled_data.items() if k.startswith("company_")},
        products_data=[assembled_data],
        overall_compliance=compliance_result,
    )
    pdf_path = output_dir / f"{product_id}.pdf"
    pdf_path.write_bytes(pdf_bytes)

    # Multilingual re-render (if requested)
    multilingual_paths: dict[str, str] = {}
    target_langs = product_dict.get("target_languages") or []
    if isinstance(target_langs, str):
        target_langs = json.loads(target_langs)

    if target_langs:
        try:
            from modules.nlp.services.translation import translate_dict as _translate_dict
            source_lang = product_dict.get("source_language", "fr")
            _NON_TRANSLATE = {
                "id", "company_id", "product_sku", "hs_code", "photo_paths",
                "product_photo_path", "product_photo_base64", "company_logo_base64",
                "photo_is_ai_generated", "photo_is_placeholder",
                "generation_timestamp", "generation_year",
                "compliance_score", "compliance_flags", "compliance_blocking_issues",
                "compliance_market_gaps", "compliance_passed",
                "cert_verification_results", "ai_photo_analyses", "ai_action_log",
                "completeness", "target_markets", "target_languages", "generation_status",
            }
            translatable = {
                k: v for k, v in assembled_data.items()
                if k not in _NON_TRANSLATE and v is not None and v != ""
            }
            for lang_code in target_langs:
                lc = lang_code.lower()
                if lc == source_lang:
                    continue
                try:
                    tr = await _translate_dict({
                        "source_language": source_lang,
                        "target_languages": [lc],
                        "payload": translatable,
                    })
                    translated = tr.get(lc.upper(), {}).get("payload", {})
                    translated_data = dict(assembled_data)
                    translated_data.update(translated)
                    lang_pdf = await generate_full_catalogue_pdf(
                        company_data={k: v for k, v in translated_data.items() if k.startswith("company_")},
                        products_data=[translated_data],
                        overall_compliance=compliance_result,
                    )
                    lp = output_dir / f"{product_id}_{lc}.pdf"
                    lp.write_bytes(lang_pdf)
                    multilingual_paths[lc] = str(lp)
                except Exception as le:
                    logger.error("patch_lang_pdf_failed", lang=lc, error=str(le))
        except Exception as te:
            logger.error("patch_translation_failed", error=str(te))

    return str(pdf_path), multilingual_paths


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("/jobs/{job_id}/fields")
async def list_patchable_fields(
    job_id: str,
    db: AsyncSession = Depends(get_db_session),
):
    """
    Returns all patchable fields and their current values for a completed job.
    This powers the UI field-edit panel.
    """
    result = await db.execute(select(GenerationJob).where(GenerationJob.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != "completed":
        raise HTTPException(status_code=400, detail=f"Job is not completed (status: {job.status})")

    p_res = await db.execute(select(Product).where(Product.id == job.product_id))
    product = p_res.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    c_res = await db.execute(select(Company).where(Company.id == product.company_id))
    company = c_res.scalar_one_or_none()

    # Build field values for the UI
    fields = {}
    for f in _PATCHABLE_PRODUCT_FIELDS:
        if f.startswith("company_") and company:
            bare = f[len("company_"):]
            fields[f] = getattr(company, bare, None)
        else:
            fields[f] = getattr(product, f, None)

    multilingual = {}
    if job.multilingual_paths:
        try:
            multilingual = json.loads(job.multilingual_paths)
        except Exception:
            pass

    return {
        "job_id": job_id,
        "product_id": job.product_id,
        "fields": fields,
        "patchable_fields": sorted(_PATCHABLE_PRODUCT_FIELDS),
        "available_languages": list(multilingual.keys()),
        "download_url": f"/api/v1/catalogue/jobs/{job_id}/download",
    }


@router.patch("/jobs/{job_id}/patch-field", response_model=FieldPatchResponse)
async def patch_single_field(
    job_id: str,
    body: FieldPatchRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
):
    """
    Patch a single field on a completed catalogue and re-render the PDF.

    - Validates the field is patchable (whitelist).
    - Updates the DB record.
    - Re-assembles data and re-renders PDF without re-running the AI pipeline.
    - If regenerate_languages=True, also re-renders multilingual PDFs.
    - Returns updated download URLs immediately.

    Example:
      PATCH /api/v1/catalogue/jobs/{id}/patch-field
      {
        "field_name": "storage_conditions",
        "new_value": "Keep refrigerated at 4°C. Consume within 7 days of opening.",
        "note": "Corrected temperature requirement per lab report.",
        "regenerate_languages": true
      }
    """
    if body.field_name not in _PATCHABLE_PRODUCT_FIELDS:
        raise HTTPException(
            status_code=400,
            detail={
                "error": f"Field '{body.field_name}' is not patchable",
                "allowed_fields": sorted(_PATCHABLE_PRODUCT_FIELDS),
            }
        )

    # Load job
    result = await db.execute(select(GenerationJob).where(GenerationJob.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != "completed":
        raise HTTPException(status_code=400, detail=f"Can only patch completed jobs (status: {job.status})")

    # Load product + company
    p_res = await db.execute(select(Product).where(Product.id == job.product_id))
    product = p_res.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    c_res = await db.execute(select(Company).where(Company.id == product.company_id))
    company = c_res.scalar_one_or_none()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    # Persist the patch to DB
    field = body.field_name
    value = body.new_value

    if field.startswith("company_"):
        bare = field[len("company_"):]
        await db.execute(
            text(f"UPDATE companies SET {bare} = :v WHERE id = :id"),
            {"v": json.dumps(value) if isinstance(value, (list, dict)) else value,
             "id": company.id}
        )
    else:
        serialised = json.dumps(value) if isinstance(value, (list, dict)) else value
        await db.execute(
            text(f"UPDATE products SET {field} = :v WHERE id = :id"),
            {"v": serialised, "id": product.id}
        )
    await db.commit()

    # Build dicts for PDF re-generation
    product_dict = {c.name: getattr(product, c.name) for c in product.__table__.columns}
    company_dict = {c.name: getattr(company, c.name) for c in company.__table__.columns}

    # Re-generate PDF
    try:
        pdf_path, multilingual_paths = await _regenerate_pdf(
            job=job,
            product_dict=product_dict,
            company_dict=company_dict,
            patch_field=field,
            patch_value=value,
            settings=settings,
        )
    except Exception as e:
        logger.error("patch_pdf_regen_failed", job_id=job_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"PDF regeneration failed: {e}")

    # Update job with new multilingual paths
    if multilingual_paths:
        await db.execute(
            text("UPDATE generation_jobs SET multilingual_paths = :mp WHERE id = :id"),
            {"mp": json.dumps(multilingual_paths), "id": job_id}
        )
        await db.commit()

    # Log the patch for audit trail
    logger.info(
        "field_patched",
        job_id=job_id,
        field=field,
        note=body.note,
    )

    base = f"/api/v1/catalogue/jobs/{job_id}"
    multilingual_urls = {
        lang: f"{base}/download/{lang}"
        for lang in multilingual_paths
    }

    return FieldPatchResponse(
        job_id=job_id,
        field_name=field,
        status="patched",
        download_url=f"{base}/download",
        multilingual_urls=multilingual_urls,
        note=body.note,
    )


@router.get("/jobs/{job_id}/download/{lang}")
async def download_catalogue_language(
    job_id: str,
    lang: str,
    db: AsyncSession = Depends(get_db_session),
):
    """Download a specific language version of the catalogue."""
    result = await db.execute(select(GenerationJob).where(GenerationJob.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.status != "completed":
        raise HTTPException(status_code=404, detail="PDF not yet available")

    multilingual = {}
    if job.multilingual_paths:
        try:
            multilingual = json.loads(job.multilingual_paths)
        except Exception:
            pass

    lang_lower = lang.lower()
    if lang_lower not in multilingual:
        raise HTTPException(
            status_code=404,
            detail=f"Language '{lang}' not available. Available: {list(multilingual.keys())}"
        )

    pdf_path = Path(multilingual[lang_lower])
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF file not found on disk")

    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=f"catalogue_{lang_lower}.pdf",
    )


@router.post("/jobs/{job_id}/retranslate-field")
async def retranslate_field(
    job_id: str,
    body: RetranslateFieldRequest,
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
):
    """
    Re-runs translation for a single field and re-renders the PDF for that language.
    """
    # 1. Load job and product
    result = await db.execute(select(GenerationJob).where(GenerationJob.id == job_id))
    job = result.scalar_one_or_none()
    if not job or job.status != "completed":
        raise HTTPException(status_code=404, detail="Job not found or not completed")

    p_res = await db.execute(select(Product).where(Product.id == job.product_id))
    product = p_res.scalar_one_or_none()
    
    # 2. Get English value
    en_val = getattr(product, body.field_name, None)
    if en_val is None:
        raise HTTPException(status_code=400, detail=f"Field {body.field_name} not found")

    # 3. Call NLP translate/raw
    from modules.nlp.services.translation import translate_raw_text
    lang = body.language.lower()
    try:
        tr_res = await translate_raw_text(str(en_val), [lang])
        new_val = tr_res.get(lang, {}).get("translated", str(en_val))
    except Exception as e:
        logger.error("retranslate_failed", error=str(e))
        raise HTTPException(status_code=500, detail=f"Translation failed: {e}")

    # 4. Re-render PDF for that language only
    # We need to assemble the data for that language
    from modules.catalogue.services.assembler import assemble_product_sheet_data
    from modules.catalogue.services.compliance.engine import run_compliance_check
    from modules.catalogue.services.pdf.generator import generate_full_catalogue_pdf
    from modules.catalogue.tasks.pipeline import _ObjFromDict
    
    product_dict = {c.name: getattr(product, c.name) for c in product.__table__.columns}
    c_res = await db.execute(select(Company).where(Company.id == product.company_id))
    company = c_res.scalar_one_or_none()
    company_dict = {c.name: getattr(company, c.name) for c in company.__table__.columns}

    compliance_result = await run_compliance_check(
        product_data=product_dict,
        target_markets=product_dict.get("target_markets") or [],
        certifications=product_dict.get("certifications") or [],
    )

    assembled_data = assemble_product_sheet_data(
        product=_ObjFromDict(product_dict),
        company=_ObjFromDict(company_dict),
        compliance_result=compliance_result,
        ai_context=None,
    )

    # Translate full dict to get other fields, then override our specific one
    from modules.nlp.services.translation import translate_dict as _translate_dict
    _NON_TRANSLATE = {
        "id", "company_id", "product_sku", "hs_code", "photo_paths",
        "product_photo_path", "product_photo_base64", "company_logo_base64",
        "photo_is_ai_generated", "photo_is_placeholder", "generation_timestamp",
    }
    translatable = {k: v for k, v in assembled_data.items() if k not in _NON_TRANSLATE and v}
    
    tr_dict_res = await _translate_dict({
        "source_language": "en",
        "target_languages": [lang],
        "payload": translatable,
    })
    translated_payload = tr_dict_res.get(lang.upper(), {}).get("payload", {})
    
    # Merge
    final_data = dict(assembled_data)
    final_data.update(translated_payload)
    final_data[body.field_name] = new_val # Use the fresh one

    # Render
    pdf_bytes = await generate_full_catalogue_pdf(
        company_data={k: v for k, v in final_data.items() if k.startswith("company_")},
        products_data=[final_data],
        overall_compliance=compliance_result,
    )
    
    output_dir = Path(settings.OUTPUT_DIR) / str(product.company_id)
    lp = output_dir / f"{product.id}_{lang}.pdf"
    lp.write_bytes(pdf_bytes)

    # 5. Update job multilingual_paths
    multilingual = job.multilingual_paths or {}
    multilingual[lang] = str(lp)
    await db.execute(
        text("UPDATE generation_jobs SET multilingual_paths = :mp WHERE id = :id"),
        {"mp": json.dumps(multilingual), "id": job_id}
    )
    await db.commit()

    return {
        "field_name": body.field_name,
        "language": lang,
        "new_value": new_val,
        "pdf_regenerated": True
    }


@router.post("/jobs/{job_id}/change-language")
async def change_language(
    job_id: str,
    body: ChangeLanguageRequest,
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
):
    """
    Returns the download URL for a language, generating it if it doesn't exist.
    """
    result = await db.execute(select(GenerationJob).where(GenerationJob.id == job_id))
    job = result.scalar_one_or_none()
    if not job or job.status != "completed":
        raise HTTPException(status_code=404, detail="Job not found or not completed")

    lang = body.language.lower()
    multilingual = job.multilingual_paths or {}
    
    if lang in multilingual:
        return {
            "language": lang,
            "download_url": f"/api/v1/catalogue/jobs/{job_id}/download/{lang}",
            "already_existed": True
        }

    # Generate it
    p_res = await db.execute(select(Product).where(Product.id == job.product_id))
    product = p_res.scalar_one_or_none()
    
    product_dict = {c.name: getattr(product, c.name) for c in product.__table__.columns}
    c_res = await db.execute(select(Company).where(Company.id == product.company_id))
    company = c_res.scalar_one_or_none()
    company_dict = {c.name: getattr(company, c.name) for c in company.__table__.columns}

    # Re-use _regenerate_pdf but with new language
    # Actually _regenerate_pdf takes a patch field. I'll just use the logic from pipeline.py
    from modules.catalogue.services.assembler import assemble_product_sheet_data
    from modules.catalogue.services.compliance.engine import run_compliance_check
    from modules.catalogue.services.pdf.generator import generate_full_catalogue_pdf
    from modules.catalogue.tasks.pipeline import _ObjFromDict
    from modules.nlp.services.translation import translate_dict as _translate_dict

    compliance_result = await run_compliance_check(
        product_data=product_dict,
        target_markets=product_dict.get("target_markets") or [],
        certifications=product_dict.get("certifications") or [],
    )
    assembled_data = assemble_product_sheet_data(
        product=_ObjFromDict(product_dict),
        company=_ObjFromDict(company_dict),
        compliance_result=compliance_result,
        ai_context=None,
    )

    _NON_TRANSLATE = {
        "id", "company_id", "product_sku", "hs_code", "photo_paths",
        "product_photo_path", "product_photo_base64", "company_logo_base64",
        "photo_is_ai_generated", "photo_is_placeholder", "generation_timestamp",
    }
    translatable = {k: v for k, v in assembled_data.items() if k not in _NON_TRANSLATE and v}
    
    tr_dict_res = await _translate_dict({
        "source_language": "en",
        "target_languages": [lang],
        "payload": translatable,
    })
    translated_payload = tr_dict_res.get(lang.upper(), {}).get("payload", {})
    
    translated_data = dict(assembled_data)
    translated_data.update(translated_payload)

    pdf_bytes = await generate_full_catalogue_pdf(
        company_data={k: v for k, v in translated_data.items() if k.startswith("company_")},
        products_data=[translated_data],
        overall_compliance=compliance_result,
    )
    
    output_dir = Path(settings.OUTPUT_DIR) / str(product.company_id)
    lp = output_dir / f"{product.id}_{lang}.pdf"
    lp.write_bytes(pdf_bytes)

    multilingual[lang] = str(lp)
    await db.execute(
        text("UPDATE generation_jobs SET multilingual_paths = :mp WHERE id = :id"),
        {"mp": json.dumps(multilingual), "id": job_id}
    )
    await db.commit()

    return {
        "language": lang,
        "download_url": f"/api/v1/catalogue/jobs/{job_id}/download/{lang}",
        "already_existed": False
    }
