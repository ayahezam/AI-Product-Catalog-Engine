"""
ExportConnect — Generation endpoints.
POST /generate, GET /jobs/{id}, GET /jobs/{id}/download.
"""

import json
import uuid
from pathlib import Path
from typing import Optional
from pydantic import BaseModel

import aiofiles
import structlog
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, BackgroundTasks, Request
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.catalogue.api.dependencies import (
    get_db_session,
    get_app_settings,
    validate_image_file,
    validate_cert_file,
)
from config import Settings
from modules.catalogue.models.company import Company
from modules.catalogue.models.product import Product
from modules.catalogue.models.generation_job import GenerationJob
from core.auth.models import User
from core.auth.deps import get_current_user

logger = structlog.get_logger(__name__)

router = APIRouter(tags=["Generation"])


from modules.catalogue.api.limiter import limiter

@router.post("/generate", status_code=202)
@limiter.limit("5/minute")
async def generate_catalogue(
    background_tasks: BackgroundTasks,
    request: Request,
    # ── Company fields ────────────────────────────────────────────────
    company_name: str = Form(...),
    company_country: str = Form(default="Algeria"),
    company_tagline: Optional[str] = Form(default=None),
    company_history: Optional[str] = Form(default=None),
    company_main_activity: Optional[str] = Form(default=None),
    company_export_years: Optional[str] = Form(default=None),
    company_served_markets: Optional[str] = Form(default=None),  # JSON string
    company_industrial_capacity: Optional[str] = Form(default=None),
    company_quality_vision: Optional[str] = Form(default=None),
    company_esg_commitments: Optional[str] = Form(default=None),

    # ── Product fields — Section 1 ────────────────────────────────────
    product_name_fr: str = Form(...),
    product_name_en: Optional[str] = Form(default=None),
    product_sku: str = Form(""),  # Default to empty string to prevent Pydantic 'Field required' 422
    hs_code: Optional[str] = Form(default=None),
    brand: Optional[str] = Form(default=None),
    country_of_origin: str = Form(default="Algeria"),

    # ── Section 3 — Technical ─────────────────────────────────────────
    composition: Optional[str] = Form(default=None),
    dimensions: Optional[str] = Form(default=None),
    net_weight: Optional[str] = Form(default=None),
    gross_weight: Optional[str] = Form(default=None),
    tolerances: Optional[str] = Form(default=None),
    applicable_norms: Optional[str] = Form(default=None),
    shelf_life: Optional[str] = Form(default=None),
    expiry_date: Optional[str] = Form(default=None),
    storage_conditions: Optional[str] = Form(default=None),

    # ── Section 4 — Quality ───────────────────────────────────────────
    quality_norms: Optional[str] = Form(default=None),
    regulatory_compliance_eu: Optional[str] = Form(default=None),
    regulatory_compliance_usa: Optional[str] = Form(default=None),
    regulatory_compliance_other: Optional[str] = Form(default=None),
    tests_performed: Optional[str] = Form(default=None),

    # ── Section 5 — Certifications ────────────────────────────────────
    certifications: Optional[str] = Form(default=None),  # JSON string

    # ── Section 6 — Logistics ─────────────────────────────────────────
    packaging_type: Optional[str] = Form(default=None),
    packaging_description: Optional[str] = Form(default=None),
    units_per_carton: Optional[str] = Form(default=None),
    cartons_per_pallet: Optional[str] = Form(default=None),
    cbm_volume: Optional[str] = Form(default=None),
    pallet_weight: Optional[str] = Form(default=None),
    incoterms_available: Optional[str] = Form(default=None),  # JSON string
    departure_ports: Optional[str] = Form(default=None),      # JSON string

    # ── Section 7 — Production ────────────────────────────────────────
    monthly_capacity: Optional[str] = Form(default=None),
    moq: Optional[str] = Form(default=None),
    lead_time_days: Optional[str] = Form(default=None),
    volume_flexibility: Optional[str] = Form(default=None),

    # ── Section 8 — Pricing ───────────────────────────────────────────
    price_currency: Optional[str] = Form(default=None),
    price_indicative: Optional[str] = Form(default=None),
    payment_conditions: Optional[str] = Form(default=None),
    volume_discounts: Optional[str] = Form(default=None),

    # ── Section 9 — ESG ───────────────────────────────────────────────
    raw_material_origin: Optional[str] = Form(default=None),
    batch_traceability: Optional[str] = Form(default=None),
    environmental_impact: Optional[str] = Form(default=None),
    social_commitments: Optional[str] = Form(default=None),

    # ── Section 10 — Contacts ─────────────────────────────────────────
    commercial_contact_name: Optional[str] = Form(default=None),
    commercial_contact_email: Optional[str] = Form(default=None),
    commercial_contact_phone: Optional[str] = Form(default=None),
    quality_contact_name: Optional[str] = Form(default=None),
    quality_contact_email: Optional[str] = Form(default=None),
    quality_contact_phone: Optional[str] = Form(default=None),

    # ── Descriptions ──────────────────────────────────────────────────
    description_fr: Optional[str] = Form(default=None),
    description_en: Optional[str] = Form(default=None),
    buyer_benefits_fr: Optional[str] = Form(default=None),  # JSON string
    buyer_benefits_en: Optional[str] = Form(default=None),
    export_arguments_fr: Optional[str] = Form(default=None),
    export_arguments_en: Optional[str] = Form(default=None),
    esg_statement_fr: Optional[str] = Form(default=None),
    esg_statement_en: Optional[str] = Form(default=None),

    # ── Target config ─────────────────────────────────────────────────
    target_markets: Optional[str] = Form(default=None),    # JSON string
    target_languages: Optional[str] = Form(default=None),  # JSON string
    requested_languages: str = Form(default="en"),         # Comma-separated: "en,fr,ar"

    # ── Extraction metadata ───────────────────────────────────────────────
    source_language: str = Form(default="fr"),
    extraction_session_id: Optional[str] = Form(default=None),

    # ── File uploads ──────────────────────────────────────────────────
    company_logo: Optional[UploadFile] = File(default=None),
    product_photos: list[UploadFile] = File(default=[]),
    cert_documents: list[UploadFile] = File(default=[]),

    # ── Dependencies ──────────────────────────────────────────────────
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
):
    """
    Accept product + company data via multipart form, create records,
    dispatch Celery generation task, return job_id immediately.
    """

    # ── 1. Validate mandatory fields (manually for better error reporting) ──
    if not product_name_fr or not product_name_fr.strip():
        raise HTTPException(status_code=422, detail="product_name_fr: Field required")
    if not product_sku or not product_sku.strip():
        try:
            form_data = await request.form()
            keys = list(form_data.keys())
        except:
            keys = ["could not read form"]
        logger.error("missing_product_sku", received_keys=keys)
        raise HTTPException(status_code=422, detail="product_sku: Field required")

    # ── 2. Parse JSON fields ──────────────────────────────────────────
    def parse_json(val, default=None):
        if val is None:
            return default
        try:
            # val might be a string (from Form) or already a list/dict
            if isinstance(val, str):
                return json.loads(val)
            return val
        except (json.JSONDecodeError, TypeError):
            return default

    served_markets_list = parse_json(company_served_markets, [])
    certs_list = parse_json(certifications, [])
    incoterms_list = parse_json(incoterms_available, [])
    ports_list = parse_json(departure_ports, [])
    target_markets_list = parse_json(target_markets, [])
    target_languages_list = parse_json(target_languages, [])
    buyer_benefits_fr_list = parse_json(buyer_benefits_fr, [])
    buyer_benefits_en_list = parse_json(buyer_benefits_en, [])
    export_arguments_fr_list = parse_json(export_arguments_fr, [])
    export_arguments_en_list = parse_json(export_arguments_en, [])
    
    # Parse requested_languages (comma-separated string)
    req_langs_list = [l.strip().lower() for l in requested_languages.split(",") if l.strip()]
    if "en" not in req_langs_list:
        req_langs_list.insert(0, "en") # English is master

    # ── 2. Validate file types ────────────────────────────────────────
    if company_logo and company_logo.filename:
        validate_image_file(company_logo, settings)

    for photo in product_photos:
        if photo.filename:
            validate_image_file(photo, settings)

    for cert_doc in cert_documents:
        if cert_doc.filename:
            validate_cert_file(cert_doc, settings)

    if len(product_photos) > 5:
        raise HTTPException(status_code=422, detail="Maximum 5 product photos allowed")

    if len(cert_documents) > 10:
        raise HTTPException(status_code=422, detail="Maximum 10 certification documents allowed")

    # ── 3. Create or update Company ───────────────────────────────────
    company_id = str(uuid.uuid4())
    company = Company(
        id=company_id,
        name=company_name,
        country=company_country,
        tagline=company_tagline,
        history=company_history,
        main_activity=company_main_activity,
        export_years=company_export_years,
        served_markets=served_markets_list,
        industrial_capacity=company_industrial_capacity,
        quality_vision=company_quality_vision,
        esg_commitments=company_esg_commitments,
    )
    db.add(company)
    await db.flush()

    # ── 4. Save uploaded files ────────────────────────────────────────
    product_id = str(uuid.uuid4())
    upload_dir = Path(settings.UPLOAD_DIR) / company_id / product_id
    upload_dir.mkdir(parents=True, exist_ok=True)

    # Save company logo
    logo_path = None
    if company_logo and company_logo.filename:
        logo_file_path = upload_dir / f"logo_{company_logo.filename}"
        content = await company_logo.read()
        if len(content) > settings.max_file_size_bytes:
            raise HTTPException(status_code=422, detail=f"Logo file exceeds {settings.MAX_FILE_SIZE_MB}MB limit")
        async with aiofiles.open(str(logo_file_path), "wb") as f:
            await f.write(content)
        logo_path = str(logo_file_path)
        company.logo_path = logo_path

    # Save product photos
    photo_paths = []
    for i, photo in enumerate(product_photos):
        if photo.filename:
            photo_file_path = upload_dir / f"photo_{i}_{photo.filename}"
            content = await photo.read()
            if len(content) > settings.max_file_size_bytes:
                raise HTTPException(status_code=422, detail=f"Photo {photo.filename} exceeds {settings.MAX_FILE_SIZE_MB}MB limit")
            async with aiofiles.open(str(photo_file_path), "wb") as f:
                await f.write(content)
            photo_paths.append(str(photo_file_path))

    # Save cert documents and map to certifications
    for i, cert_doc in enumerate(cert_documents):
        if cert_doc.filename:
            cert_file_path = upload_dir / f"cert_{i}_{cert_doc.filename}"
            content = await cert_doc.read()
            if len(content) > settings.max_file_size_bytes:
                raise HTTPException(status_code=422, detail=f"Cert document {cert_doc.filename} exceeds {settings.MAX_FILE_SIZE_MB}MB limit")
            async with aiofiles.open(str(cert_file_path), "wb") as f:
                await f.write(content)
            # Map document path to certification entry
            if i < len(certs_list):
                certs_list[i]["document_path"] = str(cert_file_path)

    # ── 5. Create Product record ──────────────────────────────────────
    product = Product(
        id=product_id,
        company_id=company_id,
        product_name_fr=product_name_fr,
        product_name_en=product_name_en,
        product_sku=product_sku,
        hs_code=hs_code,
        brand=brand,
        country_of_origin=country_of_origin,
        composition=composition,
        dimensions=dimensions,
        net_weight=net_weight,
        gross_weight=gross_weight,
        tolerances=tolerances,
        applicable_norms=applicable_norms,
        shelf_life=shelf_life,
        expiry_date=expiry_date,
        storage_conditions=storage_conditions,
        quality_norms=quality_norms,
        regulatory_compliance_eu=regulatory_compliance_eu,
        regulatory_compliance_usa=regulatory_compliance_usa,
        regulatory_compliance_other=regulatory_compliance_other,
        tests_performed=tests_performed,
        certifications=certs_list,
        packaging_type=packaging_type,
        packaging_description=packaging_description,
        units_per_carton=units_per_carton,
        cartons_per_pallet=cartons_per_pallet,
        cbm_volume=cbm_volume,
        pallet_weight=pallet_weight,
        incoterms_available=incoterms_list,
        departure_ports=ports_list,
        monthly_capacity=monthly_capacity,
        moq=moq,
        lead_time_days=lead_time_days,
        volume_flexibility=volume_flexibility,
        price_currency=price_currency,
        price_indicative=price_indicative,
        payment_conditions=payment_conditions,
        volume_discounts=volume_discounts,
        raw_material_origin=raw_material_origin,
        batch_traceability=batch_traceability,
        environmental_impact=environmental_impact,
        social_commitments=social_commitments,
        commercial_contact_name=commercial_contact_name,
        commercial_contact_email=commercial_contact_email,
        commercial_contact_phone=commercial_contact_phone,
        quality_contact_name=quality_contact_name,
        quality_contact_email=quality_contact_email,
        quality_contact_phone=quality_contact_phone,
        photo_paths=photo_paths,
        target_markets=target_markets_list,
        target_languages=target_languages_list,
        source_language=source_language,
        description_fr=description_fr,
        description_en=description_en,
        buyer_benefits_fr=buyer_benefits_fr_list,
        buyer_benefits_en=buyer_benefits_en_list,
        export_arguments_fr=export_arguments_fr_list,
        export_arguments_en=export_arguments_en_list,
        esg_statement_fr=esg_statement_fr,
        esg_statement_en=esg_statement_en,
        generation_status="draft",
    )
    db.add(product)
    await db.flush()

    # ── 6. Create GenerationJob record ────────────────────────────────
    job_id = str(uuid.uuid4())
    job = GenerationJob(
        id=job_id,
        product_id=product_id,
        status="queued",
        progress=0,
        current_step="Queued for generation",
        requested_languages=req_langs_list,
    )
    db.add(job)
    await db.commit()  # Commit so background task can see the records

    # ── 7. Dispatch Celery task (with async fallback) ────────────────
    celery_ok = False
    try:
        # Probe the broker before dispatching — Celery's .delay() uses lazy
        # connections and will NOT raise when Redis is down.
        import redis as _redis
        _r = _redis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
        _r.ping()  # raises redis.ConnectionError if Redis is down

        from modules.catalogue.tasks.celery_app import celery_app
        if not celery_app.control.ping():
            raise Exception("No active Celery workers found")

        from modules.catalogue.tasks.generation_task import generate_catalogue_task
        generate_catalogue_task.delay(job_id, product_id)
        celery_ok = True
    except Exception as exc:
        logger.warning("celery_dispatch_failed", error=str(exc))

    if not celery_ok:
        # Fallback: run the generation pipeline inline as a background asyncio task
        from modules.catalogue.tasks.inline_runner import run_generation_inline
        background_tasks.add_task(run_generation_inline, job_id, product_id)
        logger.info("inline_generation_dispatched", job_id=job_id, product_id=product_id)

    logger.info(
        "generation_dispatched",
        job_id=job_id,
        product_id=product_id,
        company_id=company_id,
        backend="celery" if celery_ok else "inline",
    )

    # ── 8. Return 202 ────────────────────────────────────────────────
    return {"status": "success", "job_id": job.id}


# ── POST /preview-translations ──────────────────────────────────────────────

class PreviewTranslationRequest(BaseModel):
    product_data: dict
    target_lang: str

@router.post("/preview-translations")
async def preview_translations(body: PreviewTranslationRequest):
    """
    On-the-fly translation preview for the Review Panel.
    """
    from modules.nlp.services.translation import translate_single_field

    # Map field names to field_type hints for richer translation context
    field_type_map = {
        "product_name_fr":   "product name",
        "description_fr":    "product description",
        "buyer_benefits_fr": "buyer benefit statement",
        "esg_statement_fr":  "ESG statement",
    }

    fields_to_translate = list(field_type_map.keys())
    results = {}

    for field in fields_to_translate:
        source_text = body.product_data.get(field, "")
        if source_text:
            # translate_single_field returns {"value": str, "translated": bool, ...}
            result = await translate_single_field(
                text=source_text,
                target_lang_code=body.target_lang,
                source_lang_code="fr",
                field_type=field_type_map.get(field, "product text"),
            )
            results[field] = result["value"]
        else:
            results[field] = ""

    return {"translations": results}


@router.get("/jobs/{job_id}")
async def get_job_status(
    job_id: str,
    db: AsyncSession = Depends(get_db_session),
):
    """Return generation job status with progress."""
    result = await db.execute(select(GenerationJob).where(GenerationJob.id == job_id))
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    response = {
        "job_id": job.id,
        "status": job.status,
        "progress": job.progress,
        "current_step": job.current_step,
        "error_message": job.error_message,
    }

    if job.status == "completed":
        # Try to get company name for a pretty URL
        filename = "catalogue.pdf"
        try:
            product_res = await db.execute(select(Product).where(Product.id == job.product_id))
            product = product_res.scalar_one_or_none()
            if product:
                company_res = await db.execute(select(Company).where(Company.id == product.company_id))
                company = company_res.scalar_one_or_none()
                if company:
                    safe_name = "".join(c for c in company.name if c.isalnum() or c in (' ', '_', '-')).strip().replace(" ", "_")
                    filename = f"{safe_name}_catalogue.pdf"
        except Exception as exc:
            logger.warning("job_status_filename_lookup_failed", job_id=job_id, error=str(exc))
            
        response["download_url"] = f"/api/v1/catalogue/jobs/{job_id}/download/{filename}"
        
        # Add multilingual links if they exist
        if job.multilingual_paths:
            try:
                paths = json.loads(job.multilingual_paths)
                response["multilingual_urls"] = {
                    lang: f"/api/v1/catalogue/jobs/{job_id}/download/{lang}"
                    for lang in paths.keys()
                }
            except:
                pass

    return response


@router.get("/jobs/{job_id}/download")
@router.get("/jobs/{job_id}/download/{filename}")
async def download_catalogue(
    job_id: str,
    filename: Optional[str] = None,
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
):
    """
    Download the generated PDF.
    HTTP 404 if job not completed.
    HTTP 403 if STRICT_VALIDATION_MODE and product not validated.
    """
    result = await db.execute(select(GenerationJob).where(GenerationJob.id == job_id))
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.status != "completed":
        raise HTTPException(status_code=404, detail="PDF not yet available. Job status: " + job.status)

    if not job.result_path:
        raise HTTPException(status_code=404, detail="PDF file path not set")

    # Check strict validation mode
    product_result = await db.execute(select(Product).where(Product.id == job.product_id))
    product = product_result.scalar_one_or_none()
    
    if settings.STRICT_VALIDATION_MODE and product and product.generation_status != "validated":
        raise HTTPException(
            status_code=403,
            detail={
                "error": "validation_required",
                "message": "This product sheet has not been human-validated.",
                "current_status": product.generation_status,
                "validate_url": f"/api/v1/products/{product.id}/validate"
            }
        )

    pdf_path = Path(job.result_path)
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF file not found on disk")

    # Get company name for filename
    product_result = await db.execute(
        select(Product).where(Product.id == job.product_id)
    )
    product = product_result.scalar_one_or_none()
    company_name = "catalogue"
    if product:
        company_result = await db.execute(
            select(Company).where(Company.id == product.company_id)
        )
        company = company_result.scalar_one_or_none()
        if company:
            company_name = company.name.replace(" ", "_")

    # Sanitize filename (remove non-ascii or special chars that might break headers)
    safe_name = "".join(c for c in company_name if c.isalnum() or c in (' ', '_', '-')).strip().replace(" ", "_")
    if not safe_name:
        safe_name = "catalogue"
        
    final_filename = f"{safe_name}_catalogue.pdf"

    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=final_filename
    )


@router.get("/debug/assembled/{product_id}")
async def debug_assembled_data(
    product_id: str,
    db: AsyncSession = Depends(get_db_session),
):
    """Debug endpoint: returns the raw assembled data dict for a product."""
    from modules.catalogue.tasks.generation_task import _load_data
    from modules.catalogue.tasks.pipeline import _ObjFromDict
    from modules.catalogue.services.assembler import assemble_product_sheet_data
    from modules.catalogue.services.compliance.engine import run_compliance_check
    
    try:
        product_dict, company_dict = _load_data(product_id)
        product_obj = _ObjFromDict(product_dict)
        company_obj = _ObjFromDict(company_dict)
        
        # We don't run full AI here for speed, just a mock AI context if needed
        compliance_result = await run_compliance_check(
            product_data=product_dict,
            target_markets=product_dict.get("target_markets", []),
            certifications=product_dict.get("certifications", []),
        )
        
        assembled_data = assemble_product_sheet_data(
            product=product_obj,
            company=company_obj,
            compliance_result=compliance_result,
            ai_context=None,
        )
        return assembled_data
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/demo/coconut-oil")
async def demo_coconut_oil(
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db_session),
):
    """
    Demo endpoint: Generates a full catalogue for 'Algerian Pure Naturals' Coconut Oil.
    """
    company_id = "demo-company-123"
    product_id = "demo-product-oil-1"
    
    # Check if records exist
    from sqlalchemy import text
    await db.execute(text("DELETE FROM products WHERE id = :id"), {"id": product_id})
    await db.execute(text("DELETE FROM companies WHERE id = :id"), {"id": company_id})
    
    company = Company(
        id=company_id,
        name="Algerian Pure Naturals",
        country="Algeria",
        tagline="Premium organic oils from the heart of Algeria",
        history="Founded in 2010 in the Béjaïa region, Algerian Pure Naturals specializes in the production and export of cold-pressed organic oils from locally sourced raw materials. With 14 years of export experience, the company has supplied buyers across France, Germany, the UAE, and Senegal.",
        main_activity="Production and export of certified organic cold-pressed vegetable oils for food industry, cosmetics, and pharmaceutical applications",
        export_years=14,
        served_markets=["EU", "Gulf", "Africa"],
        quality_vision="All products undergo third-party laboratory testing before shipment. The company holds ISO 22000 food safety certification and is Ecocert-certified for organic production.",
        esg_commitments="Raw materials are sourced exclusively from partner farms within 150km of the production facility, minimizing transport emissions. The company invests 3% of annual revenue in local farmer training programs.",
    )
    
    product = Product(
        id=product_id,
        company_id=company_id,
        product_name_fr="Huile de Coco Vierge Bio — Pression à Froid",
        product_name_en="",  # To be generated
        product_sku="OIL-CCO-BIO-500",
        hs_code="",  # To be suggested
        brand="Algerian Pure Naturals",
        country_of_origin="Algeria (Béjaïa region)",
        composition="100% pure virgin coconut oil, cold-pressed, unrefined, no additives, no preservatives, no bleaching",
        dimensions="Bottle: 72mm diameter × 195mm height",
        net_weight="500ml (approx. 455g)",
        gross_weight="approx. 620g (including glass bottle and outer packaging)",
        tolerances="±2% fill volume",
        applicable_norms="EU Regulation 1169/2011 (food labelling), EU Organic Regulation 2018/848, Codex Alimentarius CODEX STAN 240-2003",
        shelf_life="24 months from production date",
        storage_conditions="Store in a cool, dry place away from direct sunlight. Optimal temperature: 15–25°C. Natural solidification below 24°C is normal.",
        quality_norms="ISO 22000:2018 Food Safety Management",
        regulatory_compliance_eu="Compliant — EU Organic Regulation 2018/848, EU Novel Food check: coconut oil is not a novel food, no restriction",
        regulatory_compliance_usa="FDA GRAS status for coconut oil. No import restrictions. Country of origin labelling required.",
        regulatory_compliance_other="Gulf: no specific restrictions. Halal certification available on request.",
        tests_performed="Peroxide value, free fatty acid content, moisture content, iodine value, saponification value — conducted per batch by accredited laboratory (CACQE Algeria)",
        certifications=[
            {"name": "Organic / Agriculture Biologique", "certifying_body": "Ecocert SA", "status": "Active", "valid_until": "2026-12-31", "verified": True},
            {"name": "ISO 22000:2018", "certifying_body": "Bureau Veritas Algeria", "status": "Active", "valid_until": "2027-03-15", "verified": True}
        ],
        packaging_type="Glass bottle, dark amber, tamper-evident cap",
        packaging_description="500ml dark amber glass bottle with printed label (FR/EN bilingual), individual cardboard sleeve, 12 bottles per master carton",
        units_per_carton=12,
        cartons_per_pallet=60,
        cbm_volume="0.042 m³ per carton",
        pallet_weight="approx. 420kg gross",
        incoterms_available=["EXW", "FOB", "CIF", "DAP"],
        departure_ports=["Algiers", "Béjaïa"],
        monthly_capacity="8,000 units (500ml)",
        moq="500 units (approx. 42 cartons)",
        lead_time_days="14–21",
        price_currency="EUR",
        price_indicative="€4.20–€5.80",
        payment_conditions="30% deposit, 70% against B/L copy",
        volume_discounts="5% from 2,000 units, 10% from 5,000 units",
        raw_material_origin="Coconuts sourced from certified organic farms in Côte d'Ivoire and Ghana",
        batch_traceability="Full lot traceability from raw material receipt to finished product shipment",
        environmental_impact="Production facility uses 40% solar energy. All packaging materials are recyclable.",
        social_commitments="Local workforce: 85% of production staff are from the Béjaïa region.",
        commercial_contact_name="Mme. Lynda Meziani — Export Manager",
        commercial_contact_email="l.meziani@algerian-pure-naturals.dz",
        commercial_contact_phone="+213 34 20 11 xx",
        target_markets=["EU", "Gulf", "Africa"],
        target_languages=["EN", "FR"],
        photo_paths=[],  # Will trigger generation
        generation_status="draft",
    )
    
    db.add(company)
    db.add(product)
    
    job_id = f"demo-job-{uuid.uuid4()}"
    job = GenerationJob(
        id=job_id,
        product_id=product_id,
        status="queued",
        progress=0,
        current_step="Queued for demo generation",
    )
    db.add(job)
    await db.commit()
    
    # ── 7. Dispatch Celery task (with inline fallback) ────────────────
    celery_ok = False
    try:
        from config import settings
        import redis as _redis
        _r = _redis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
        _r.ping()  # Raises redis.ConnectionError if Redis is down

        from modules.catalogue.tasks.celery_app import celery_app
        if not celery_app.control.ping(timeout=2):
            raise Exception("No active Celery workers found")

        from modules.catalogue.tasks.generation_task import generate_catalogue_task
        generate_catalogue_task.delay(job_id, product_id)
        celery_ok = True
    except Exception as exc:
        logger.warning("demo_celery_dispatch_failed", error=str(exc))

    if not celery_ok:
        # Fallback: run the generation pipeline inline
        from modules.catalogue.tasks.inline_runner import run_generation_inline
        background_tasks.add_task(run_generation_inline, job_id, product_id)
        logger.info("demo_inline_generation_dispatched", job_id=job_id, product_id=product_id)

    return {
        "message": "Demo coconut oil catalogue generation queued",
        "job_id": job_id,
        "poll_url": f"/api/v1/catalogue/jobs/{job_id}",
        "backend": "celery" if celery_ok else "inline"
    }

