"""
ExportConnect — Shared Generation Pipeline.
Contains the core async logic used by both Celery and Inline runners.
"""

import asyncio
import json
import traceback
from datetime import datetime, timezone
from pathlib import Path
import structlog

from config import get_settings

logger = structlog.get_logger(__name__)

def _get_settings():
    """Lazy-load settings so .env is fully parsed before first access."""
    from config import get_settings as _gs
    return _gs()

class _ObjFromDict:
    def __init__(self, d):
        self.__dict__.update(d)

async def _run_ai_pipeline(product_dict: dict, photo_paths: list[str]) -> dict:
    from modules.catalogue.services.sanitizer import build_safe_prompt_context
    from modules.catalogue.services.ai.nlp_engine import (
        generate_commercial_description,
        generate_buyer_benefits,
        generate_export_arguments,
        generate_esg_statement,
        generate_product_name_en,
        suggest_hs_code,
    )
    from modules.catalogue.services.ai.vision_engine import analyze_product_photo

    safe_ctx = build_safe_prompt_context(product_dict)

    # ── RAG Integration ───────────────────────────────────────────────────
    # NOTE: Per-section RAG retrieval is now handled internally by each
    # generation function in nlp_engine.py (via _retrieve_section_context).
    # Each function builds a section-specific query, retrieves filtered
    # context from ChromaDB, and injects it into its prompt template.
    # No single-query RAG call is needed here anymore.

    nlp_tasks = [
        generate_commercial_description(safe_ctx),
        generate_buyer_benefits(safe_ctx),
        generate_export_arguments(safe_ctx),
        generate_esg_statement(safe_ctx),
        generate_product_name_en(safe_ctx),
        suggest_hs_code(safe_ctx),
    ]

    vision_tasks = []
    for path in photo_paths:
        if path and Path(path).exists():
            vision_tasks.append(analyze_product_photo(path))

    all_tasks = nlp_tasks + vision_tasks
    results = await asyncio.gather(*all_tasks, return_exceptions=True)

    def _safe_result(idx, default):
        r = results[idx]
        if isinstance(r, Exception):
            logger.error("ai_task_exception", index=idx, error=str(r))
            return default
        return r

    ai_context = {
        "ai_commercial_description": _safe_result(0, ""),
        "ai_buyer_benefits": _safe_result(1, []),
        "ai_export_arguments": _safe_result(2, []),
        "ai_esg_statement": _safe_result(3, ""),
        "ai_product_name_en": _safe_result(4, product_dict.get("product_name_en", "")),
        "ai_hs_code_suggestion": _safe_result(5, ""),
    }

    vision_results = []
    for i in range(len(nlp_tasks), len(results)):
        r = results[i]
        if isinstance(r, Exception):
            vision_results.append({"overall_score": 50, "analysis_source": "error"})
        else:
            vision_results.append(r)
    ai_context["ai_photo_analyses"] = vision_results

    ai_context["ai_action_log"] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "nlp_tasks_count": len(nlp_tasks),
        "vision_tasks_count": len(vision_tasks),
        "status": "completed_with_errors" if any(isinstance(r, Exception) for r in results) else "completed",
    }

    return ai_context

async def run_core_pipeline(job_id: str, product_id: str, 
                            update_job_fn, update_product_fn, load_data_fn, load_job_fn=None):
    """
    The main generation logic.
    update_job_fn: async or sync function to update job record
    update_product_fn: async or sync function to update product record
    load_data_fn: async or sync function to load product/company
    load_job_fn: optional async or sync function to load job
    """
    
    # helper for potentially async vs sync update functions
    async def _update_job(**kwargs):
        if asyncio.iscoroutinefunction(update_job_fn):
            await update_job_fn(job_id, **kwargs)
        else:
            update_job_fn(job_id, **kwargs)

    async def _update_product(**kwargs):
        if asyncio.iscoroutinefunction(update_product_fn):
            await update_product_fn(product_id, **kwargs)
        else:
            update_product_fn(product_id, **kwargs)

    try:
        # Load
        await _update_job(status="processing", progress=0, current_step="Loading data")
        if asyncio.iscoroutinefunction(load_data_fn):
            product_dict, company_dict = await load_data_fn(product_id)
        else:
            product_dict, company_dict = load_data_fn(product_id)

        job_dict = {}
        if load_job_fn:
            if asyncio.iscoroutinefunction(load_job_fn):
                job_dict = await load_job_fn(job_id)
            else:
                job_dict = load_job_fn(job_id)
        
        # Base language: always English. Translation happens after assembly.
        # Ensure product names are set for AI pipeline
        if not product_dict.get("product_name_en"):
             product_dict["product_name_en"] = product_dict.get("product_name_fr", "")

        # ── Normalize (ALWAYS first transformation) ──
        await _update_job(progress=5, current_step="Normalizing data")
        from modules.catalogue.services.normalization import normalize_product_data
        product_dict = normalize_product_data(product_dict)
        logger.info("normalization_complete",
                     normalizations=product_dict.get("_normalizations_applied", []))

        # ── Completeness check (gates generation) ──
        await _update_job(progress=8, current_step="Checking data completeness")
        from modules.catalogue.services.completeness import calculate_data_completeness
        completeness = calculate_data_completeness(product_dict)
        logger.info("completeness_calculated",
                     score=completeness["score"],
                     level=completeness["level"],
                     missing_critical=completeness["missing_critical"])

        if completeness["level"] == 0:
            raise ValueError(
                f"Cannot generate: missing critical fields: "
                f"{completeness['missing_critical']}"
            )

        product_obj = _ObjFromDict(product_dict)
        company_obj = _ObjFromDict(company_dict)

        # Validate
        await _update_job(progress=10, current_step="Validating data")
        if not product_dict.get("product_name_fr") or not product_dict.get("product_sku"):
            raise ValueError("product_name_fr and product_sku are mandatory")

        # Photos & AI
        await _update_job(progress=20, current_step="Running AI processes")
        
        photo_paths_raw = product_dict.get("photo_paths")
        if isinstance(photo_paths_raw, str):
            photo_paths = json.loads(photo_paths_raw)
        else:
            photo_paths = photo_paths_raw or []

        photo_is_ai_generated = False
        photo_is_placeholder = False
        primary_photo = None

        if not photo_paths or (len(photo_paths) == 1 and not photo_paths[0]):
            from modules.catalogue.services.ai.image_generator import generate_product_image
            gen_result = await generate_product_image(
                product_name=product_dict.get("product_name_en") or product_dict.get("product_name_fr"),
                product_category=product_dict.get("category", "Product"),
                company_id=str(product_dict.get("company_id")),
                product_id=product_id
            )
            primary_photo = gen_result["image_path"]
            photo_is_ai_generated = (gen_result["generation_method"] == "gemini")
            photo_is_placeholder = (gen_result["generation_method"] == "pillow_placeholder")
            photo_paths = [primary_photo]
        else:
            primary_photo = photo_paths[0]

        try:
            ai_context = await _run_ai_pipeline(product_dict, photo_paths)
        except Exception as ai_exc:
            logger.error(
                "ai_pipeline_fatal",
                error=str(ai_exc),
                hint="Continuing with empty AI fields",
            )
            ai_context = {
                "ai_commercial_description": "",
                "ai_buyer_benefits": [],
                "ai_export_arguments": [],
                "ai_esg_statement": "",
                "ai_product_name_en": product_dict.get("product_name_en", ""),
                "ai_hs_code_suggestion": "",
                "ai_photo_analyses": [],
                "ai_action_log": {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "status": "failed",
                    "error": str(ai_exc),
                },
            }

        # Compliance
        await _update_job(progress=55, current_step="Running compliance check")
        target_markets = product_dict.get("target_markets") or []
        if isinstance(target_markets, str): target_markets = json.loads(target_markets)
        certifications = product_dict.get("certifications") or []
        if isinstance(certifications, str): certifications = json.loads(certifications)

        from modules.catalogue.services.compliance.engine import run_compliance_check
        compliance_result = await run_compliance_check(
            product_data=product_dict,
            target_markets=target_markets,
            certifications=certifications,
        )

        # Assemble
        await _update_job(progress=65, current_step="Assembling final document")
        from modules.catalogue.services.assembler import assemble_product_sheet_data
        assembled_data = assemble_product_sheet_data(
            product=product_obj,
            company=company_obj,
            compliance_result=compliance_result,
            ai_context=ai_context,
        )
        assembled_data["completeness"] = completeness
        import base64
        import mimetypes
        import os

        # Helper to find file robustly
        def _get_abs_path(path_str):
            if not path_str: return None
            p = Path(path_str)
            if p.is_absolute():
                return p if p.exists() else None
            # Try relative to current dir
            if p.exists(): return p.absolute()
            # Try relative to project root (assuming we are in a subfolder or similar)
            # but usually we are at root.
            return None

        # Encode All Product Photos to Base64
        product_photos_base64 = []
        for photo_path in photo_paths:
            p_photo = _get_abs_path(photo_path)
            if p_photo:
                try:
                    mime_type, _ = mimetypes.guess_type(str(p_photo))
                    with open(p_photo, "rb") as f:
                        encoded_string = base64.b64encode(f.read()).decode("utf-8")
                        product_photos_base64.append(f"data:{mime_type or 'image/jpeg'};base64,{encoded_string}")
                except Exception as e:
                    logger.error("photo_base64_conversion_failed", path=str(p_photo), error=str(e))
        
        photo_base64 = product_photos_base64[0] if product_photos_base64 else None

        # Encode Company Logo to Base64
        company_logo_path = company_dict.get("logo_path")
        company_logo_base64 = None
        p_logo = _get_abs_path(company_logo_path)
        if p_logo:
            try:
                mime_type, _ = mimetypes.guess_type(str(p_logo))
                with open(p_logo, "rb") as f:
                    encoded_string = base64.b64encode(f.read()).decode("utf-8")
                    company_logo_base64 = f"data:{mime_type or 'image/jpeg'};base64,{encoded_string}"
            except Exception as e:
                logger.error("company_logo_base64_conversion_failed", path=str(p_logo), error=str(e))

        assembled_data["product_photo_path"] = str(Path(primary_photo).as_posix()) if primary_photo else None
        assembled_data["product_photo_base64"] = photo_base64
        assembled_data["product_image_base64"] = photo_base64
        assembled_data["product_photos_base64"] = product_photos_base64
        assembled_data["company_logo_base64"] = company_logo_base64
        assembled_data["photo_is_ai_generated"] = photo_is_ai_generated
        assembled_data["photo_is_placeholder"] = photo_is_placeholder

        # PDF Generate
        await _update_job(progress=75, current_step="Generating PDF document")
        from modules.catalogue.services.pdf.generator import generate_full_catalogue_pdf
        
        company_data = {k: v for k, v in assembled_data.items() if k.startswith("company_")}
        company_data.update({
            "generation_timestamp": assembled_data.get("generation_timestamp"),
            "generation_year": assembled_data.get("generation_year"),
            "compliance_score": assembled_data.get("compliance_score"),
        })

        pdf_bytes = await generate_full_catalogue_pdf(
            company_data=company_data,
            products_data=[assembled_data],
            overall_compliance=compliance_result,
        )

        # Save & Finalize
        await _update_job(progress=90, current_step="Saving and finalizing")
        settings = _get_settings()
        company_id_val = product_dict.get("company_id", "unknown")
        output_dir = Path(settings.OUTPUT_DIR) / company_id_val
        output_dir.mkdir(parents=True, exist_ok=True)
        pdf_path = output_dir / f"{product_id}.pdf"
        pdf_path.write_bytes(pdf_bytes)

        # ── STEP: Multilingual PDF Generation ────────────────────────────────
        # For each requested target language, translate assembled_data and
        # render a separate PDF file saved as {product_id}_{lang}.pdf
        
        # Priority: use requested_languages from job if available, fallback to product's target_languages
        target_languages = job_dict.get("requested_languages") or product_dict.get("target_languages") or []
        if isinstance(target_languages, str):
            import json as _json
            target_languages = _json.loads(target_languages)

        multilingual_pdfs: dict[str, str] = {
            "en": str(pdf_path)
        }  # lang_code -> path

        if target_languages:
            await _update_job(progress=82, current_step="Generating multilingual PDFs")
            try:
                from modules.nlp.services.translation import translate_dict as _translate_dict

                # Base language: always English. Translation happens after assembly.
                source_lang = "en"

                # Build translatable payload from assembled_data
                # Only translate text fields, skip structural/numeric keys
                _NON_TRANSLATE = {
                    "id", "company_id", "product_sku", "hs_code", "photo_paths",
                    "product_photo_path", "product_photo_base64", "company_logo_base64",
                    "photo_is_ai_generated", "photo_is_placeholder", "generation_timestamp",
                    "generation_year", "compliance_score", "compliance_flags",
                    "compliance_blocking_issues", "compliance_market_gaps", "compliance_passed",
                    "cert_verification_results", "ai_photo_analyses", "ai_action_log",
                    "completeness", "target_markets", "target_languages", "generation_status",
                }
                translatable_payload = {
                    k: v for k, v in assembled_data.items()
                    if k not in _NON_TRANSLATE and v is not None and v != ""
                }

                for lang_code in target_languages:
                    lang_code_lower = lang_code.lower()
                    # Skip if already the source language
                    if lang_code_lower == source_lang:
                        continue
                    try:
                        translation_result = await _translate_dict({
                            "source_language": source_lang,
                            "target_languages": [lang_code_lower],
                            "payload": translatable_payload,
                        })
                        translated_payload = translation_result.get(
                            lang_code_lower.upper(), {}
                        ).get("payload", {})

                        # Merge translated fields into a copy of assembled_data
                        translated_data = dict(assembled_data)
                        translated_data.update(translated_payload)

                        # Generate PDF for this language
                        lang_pdf_bytes = await generate_full_catalogue_pdf(
                            company_data={k: v for k, v in translated_data.items() if k.startswith("company_")},
                            products_data=[translated_data],
                            overall_compliance=compliance_result,
                        )
                        lang_pdf_path = output_dir / f"{product_id}_{lang_code_lower}.pdf"
                        lang_pdf_path.write_bytes(lang_pdf_bytes)
                        multilingual_pdfs[lang_code_lower] = str(lang_pdf_path)
                        logger.info("multilingual_pdf_saved", lang=lang_code_lower,
                                    path=str(lang_pdf_path))
                    except Exception as lang_exc:
                        logger.error("multilingual_pdf_failed", lang=lang_code_lower,
                                     error=str(lang_exc))
            except Exception as trans_exc:
                logger.error("translation_step_failed", error=str(trans_exc))
                # Non-fatal: continue without translated PDFs

        await _update_product(
            compliance_score=compliance_result["score"],
            compliance_flags=compliance_result["flags"],
            compliance_blocking_issues=compliance_result["blocking_issues"],
            pdf_path=str(pdf_path),
            generation_status="ready_for_review",
            product_name_en=ai_context["ai_product_name_en"],
            hs_code=ai_context["ai_hs_code_suggestion"],
            description_en=ai_context["ai_commercial_description"],
            buyer_benefits_en=ai_context["ai_buyer_benefits"],
            export_arguments_en=ai_context["ai_export_arguments"],
            esg_statement_en=ai_context["ai_esg_statement"],
            updated_at=datetime.now(timezone.utc).isoformat(),
        )

        await _update_job(
            status="completed",
            progress=100,
            current_step="Completed",
            result_path=str(pdf_path),
            multilingual_paths=json.dumps(multilingual_pdfs),
            completed_at=datetime.now(timezone.utc).isoformat(),
        )

    except Exception as e:
        logger.error("pipeline_failed", job_id=job_id, error=str(e))
        raise e
