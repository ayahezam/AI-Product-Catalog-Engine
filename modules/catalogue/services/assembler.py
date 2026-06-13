"""
ExportConnect — Data assembler.
Merges product, company, compliance, and AI-generated data into a single
flat dict for Jinja2 PDF template rendering.
"""

from typing import Any, Optional
from datetime import datetime, timezone


def assemble_product_sheet_data(
    product: Any,
    company: Any,
    compliance_result: dict,
    ai_context: Optional[dict] = None,
) -> dict:
    """
    Merges all data sources into a single flat dict for the PDF template.

    Sources merged:
    - All product ORM fields
    - All company ORM fields (prefixed with company_)
    - compliance_result (score, flags, cert verification results)
    - ai_context (AI-generated descriptions, benefits, ESG, photo analysis)

    Every template variable must have a key in the output.
    If source field is None → value = None.
    The template renders None as "Non fourni / Not provided" in orange.

    Returns a dict ready to be passed directly to Jinja2 template render().
    """
    data: dict[str, Any] = {}

    # ── Company fields ────────────────────────────────────────────────────
    company_fields = [
        "id", "name", "logo_path", "country", "tagline",
        "history", "main_activity", "export_years", "served_markets",
        "industrial_capacity", "quality_vision", "esg_commitments",
    ]
    for field in company_fields:
        value = getattr(company, field, None)
        data[f"company_{field}"] = value

    # ── Product fields — Section 1: General info ──────────────────────────
    product_fields_s1 = [
        "id", "company_id",
        "product_name_fr", "product_name_en", "product_sku",
        "hs_code", "brand", "country_of_origin",
    ]
    for field in product_fields_s1:
        data[field] = getattr(product, field, None)

    # ── Section 3: Technical characteristics ──────────────────────────────
    product_fields_s3 = [
        "composition", "dimensions", "net_weight", "gross_weight",
        "tolerances", "applicable_norms", "shelf_life", "expiry_date", "storage_conditions",
    ]
    for field in product_fields_s3:
        data[field] = getattr(product, field, None)

    # ── Section 4: Quality & compliance ───────────────────────────────────
    product_fields_s4 = [
        "quality_norms", "regulatory_compliance_eu",
        "regulatory_compliance_usa", "regulatory_compliance_other",
        "tests_performed",
    ]
    for field in product_fields_s4:
        data[field] = getattr(product, field, None)

    # ── Section 5: Certifications ─────────────────────────────────────────
    data["certifications"] = getattr(product, "certifications", None) or []

    # ── Section 6: Logistics ──────────────────────────────────────────────
    product_fields_s6 = [
        "packaging_type", "packaging_description",
        "units_per_carton", "cartons_per_pallet",
        "cbm_volume", "pallet_weight",
        "incoterms_available", "departure_ports",
    ]
    for field in product_fields_s6:
        data[field] = getattr(product, field, None)

    # ── Section 7: Production & MOQ ───────────────────────────────────────
    product_fields_s7 = [
        "monthly_capacity", "moq", "lead_time_days", "volume_flexibility",
    ]
    for field in product_fields_s7:
        data[field] = getattr(product, field, None)

    # ── Section 8: Pricing ────────────────────────────────────────────────
    product_fields_s8 = [
        "price_currency", "price_indicative",
        "payment_conditions", "volume_discounts",
    ]
    for field in product_fields_s8:
        data[field] = getattr(product, field, None)

    # ── Section 9: ESG ────────────────────────────────────────────────────
    product_fields_s9 = [
        "raw_material_origin", "batch_traceability",
        "environmental_impact", "social_commitments",
    ]
    for field in product_fields_s9:
        data[field] = getattr(product, field, None)

    # ── Section 10: Contacts ──────────────────────────────────────────────
    product_fields_s10 = [
        "commercial_contact_name", "commercial_contact_email",
        "commercial_contact_phone",
        "quality_contact_name", "quality_contact_email", "quality_contact_phone",
    ]
    for field in product_fields_s10:
        data[field] = getattr(product, field, None)

    # ── Descriptions & content ────────────────────────────────────────────
    content_fields = [
        "description_fr", "description_en",
        "buyer_benefits_fr", "buyer_benefits_en",
        "export_arguments_fr", "export_arguments_en",
        "esg_statement_fr", "esg_statement_en",
    ]
    for field in content_fields:
        data[field] = getattr(product, field, None)

    # ── Photos & targets ──────────────────────────────────────────────────
    data["photo_paths"] = getattr(product, "photo_paths", None) or []
    data["target_markets"] = getattr(product, "target_markets", None) or []
    data["target_languages"] = getattr(product, "target_languages", None) or []

    # ── Status ────────────────────────────────────────────────────────────
    data["generation_status"] = getattr(product, "generation_status", "draft")

    # ── Compliance data ───────────────────────────────────────────────────
    data["compliance_score"] = compliance_result.get("score", 0)
    data["compliance_flags"] = compliance_result.get("flags", [])
    data["compliance_blocking_issues"] = compliance_result.get("blocking_issues", [])
    data["compliance_market_gaps"] = compliance_result.get("market_gaps", {})
    data["compliance_passed"] = compliance_result.get("passed", False)
    data["cert_verification_results"] = compliance_result.get(
        "cert_verification_results", []
    )

    # ── AI-Generated Content & Merging ───────────────────────────────────
    # PRIORITY: User-filled form values ALWAYS win. AI only fills blank fields.
    if ai_context:
        user_desc_en     = getattr(product, "description_en", None)
        user_benefits_en = getattr(product, "buyer_benefits_en", None)
        user_export_en   = getattr(product, "export_arguments_en", None)
        user_esg_en      = getattr(product, "esg_statement_en", None)
        user_name_en     = getattr(product, "product_name_en", None)
        user_hs          = getattr(product, "hs_code", None)

        data["commercial_description_en"] = user_desc_en or ai_context.get("ai_commercial_description") or ""
        data["buyer_benefits_en"]         = user_benefits_en or ai_context.get("ai_buyer_benefits") or []
        data["export_arguments_en"]       = user_export_en or ai_context.get("ai_export_arguments") or []
        data["esg_statement_en"]          = user_esg_en or ai_context.get("ai_esg_statement") or ""
        data["product_name_en"]           = user_name_en or ai_context.get("ai_product_name_en") or ""

        if user_hs and user_hs != "0000.00":
            data["hs_code"] = user_hs
        else:
            ai_hs = ai_context.get("ai_hs_code_suggestion", "")
            data["hs_code"] = ai_hs if ai_hs and "0000.00" not in ai_hs else None

        data["ai_photo_analyses"] = ai_context.get("ai_photo_analyses", [])
        data["ai_action_log"]     = ai_context.get("ai_action_log", {})
    else:
        data["commercial_description_en"] = getattr(product, "description_en", None)
        data["buyer_benefits_en"]         = getattr(product, "buyer_benefits_en", None) or []
        data["export_arguments_en"]       = getattr(product, "export_arguments_en", None) or []
        data["esg_statement_en"]          = getattr(product, "esg_statement_en", None)
        data["product_name_en"]           = getattr(product, "product_name_en", None)
        data["hs_code"]                   = getattr(product, "hs_code", None)
        if data["hs_code"] == "0000.00":
            data["hs_code"] = None
        data["ai_photo_analyses"] = []
        data["ai_action_log"]     = {}

    # ── Photo Handling (Part 2 Prep) ─────────────────────────────────────
    photo_paths = data.get("photo_paths", [])
    if photo_paths and len(photo_paths) > 0:
        data["product_photo_path"] = photo_paths[0]
        data["photo_is_ai_generated"] = False
        data["photo_is_placeholder"] = False
    else:
        # These will be set by the new generation logic in Part 2
        data["product_photo_path"] = None
        data["photo_is_ai_generated"] = False
        data["photo_is_placeholder"] = True

    # ── Generation metadata ───────────────────────────────────────────────
    data["generation_timestamp"] = datetime.now(timezone.utc).isoformat()
    data["generation_year"] = datetime.now(timezone.utc).year

    return data
