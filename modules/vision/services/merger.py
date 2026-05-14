"""
Merger module.
Combines regex, rule-based, and AI results with confidence-based merging.
Returns the complete nested JSON structure with alternative candidates for user review.
"""
import copy
import logging

logger = logging.getLogger(__name__)

_EMPTY_OUTPUT = {
    "general_info": {
        "product_name": "",
        "brand": "",
        "origin": "",
        "hs_code": "",
        "certifications": [],
    },
    "technical_specs": {
        "ingredients": "",
        "net_weight": "",
        "gross_weight": "",
        "dimensions": "",
        "shelf_life": "",
        "storage_conditions": "",
        "tolerances": "",
        "applicable_norms": "",
    },
    "logistics": {
        "packaging": "",
        "packaging_description": "",
        "units_per_carton": "",
        "units_per_pallet": "",
        "cbm_volume": "",
        "pallet_weight": "",
    },
    "pricing": {
        "price": "",
        "currency": "USD",
        "incoterms": [],
        "MOQ": "",
        "payment_conditions": "",
        "volume_discounts": "",
    },
    "compliance": {
        "quality_norms": "",
        "regulatory_compliance_eu": "",
        "regulatory_compliance_usa": "",
        "regulatory_compliance_other": "",
        "tests_performed": "",
    },
    "esg": {
        "raw_material_origin": "",
        "batch_traceability": "",
        "environmental_impact": "",
        "social_commitments": "",
        "esg_statement": "",
    },
    "description": {
        "text": "",
        "key_features": [],
        "marketing": "",
        "ai_generated": False,
    },
    "contacts": {
        "email": "",
        "phone": "",
        "website": "",
        "commercial_contact_name": "",
        "quality_contact_name": "",
    },
    "metadata": {
        "confidence_score": {},
        "missing_fields": [],
        "sources": {},
        "field_candidates": {},  # dotted_field -> [(value, confidence, source), ...]
    },
}

# Maps flat field names (as returned by extractors) to (section, key) in the schema.
_REGEX_MAP = {
    "net_weight": ("technical_specs", "net_weight"),
    "gross_weight": ("technical_specs", "gross_weight"),
    "email": ("contacts", "email"),
    "phone": ("contacts", "phone"),
    "website": ("contacts", "website"),
    "hs_code": ("general_info", "hs_code"),
    "dimensions": ("technical_specs", "dimensions"),
}

_RULE_MAP = {
    "ingredients": ("technical_specs", "ingredients"),
    "origin": ("general_info", "origin"),
    "storage_conditions": ("technical_specs", "storage_conditions"),
    "shelf_life": ("technical_specs", "shelf_life"),
    "brand": ("general_info", "brand"),
    "product_name": ("general_info", "product_name"),
    "certifications": ("general_info", "certifications"),
    "packaging": ("logistics", "packaging"),
    "units_per_carton": ("logistics", "units_per_carton"),
    "moq": ("pricing", "MOQ"),
}


def merge_results(regex_fields: dict, rule_fields: dict, ai_fields: dict, ocr_confidence: float = 1.0, multi_image_data: dict | None = None) -> dict:
    """
    Confidence-based merge with candidate tracking, OCR weighting, and multi-image consistency.
    
    For each field, collect all candidates from regex, rules, and AI.
    Select the highest confidence candidate based on OCR quality.
    Return alternative candidates if confidence differs or values differ.
    """
    merged = copy.deepcopy(_EMPTY_OUTPUT)
    field_candidates: dict[str, list] = {}  # dotted -> [(value, conf, source), ...]
    consistency_flags: dict[str, dict] = {}  # dotted -> {consistent: bool, images_found: int, ...}
    
    # Collect ALL fields from all sources to build complete candidate lists
    all_fields = set()
    all_fields.update(_REGEX_MAP.values())
    all_fields.update(_RULE_MAP.values())
    
    # Also collect AI fields from nested structure
    ai_raw: dict = ai_fields.get("_raw", {})
    for section in ("general_info", "technical_specs", "logistics", "pricing", "contacts", "compliance", "esg", "description"):
        section_data = ai_raw.get(section, {})
        if isinstance(section_data, dict):
            for key in section_data.keys():
                all_fields.add((section, key))
    
    # Debug: Log input sources
    logger.info(f"Merger input: regex_fields={list(regex_fields.keys())}, rule_fields={list(rule_fields.keys())}, ai_raw_sections={list(ai_raw.keys())}")
    
    # For each field, collect candidates from all sources
    for section, key in all_fields:
        dotted = f"{section}.{key}"
        candidates: list[tuple] = []
        
        # Check regex sources (apply OCR confidence discount)
        for regex_field, (regex_sec, regex_key) in _REGEX_MAP.items():
            if (section, key) == (regex_sec, regex_key) and regex_field in regex_fields:
                value = regex_fields[regex_field]["value"]
                conf = regex_fields[regex_field].get("confidence", 0.95)
                conf = conf * ocr_confidence
                candidates.append((value, conf, "regex"))
        
        # Check rule sources (apply OCR confidence discount)
        for rule_field, (rule_sec, rule_key) in _RULE_MAP.items():
            if (section, key) == (rule_sec, rule_key) and rule_field in rule_fields:
                value = rule_fields[rule_field]["value"]
                conf = rule_fields[rule_field].get("confidence", 0.75)
                conf = conf * ocr_confidence
                candidates.append((value, conf, "rules"))
        
        # Check AI sources (no OCR discount - AI reads images directly)
        if section in ai_raw and isinstance(ai_raw[section], dict):
            if key in ai_raw[section]:
                value = ai_raw[section][key]
                if value and value != [] and value != "":
                    candidates.append((value, 0.70, "ai"))
        
        # Deduplicate candidates
        deduplicated: dict[str, tuple] = {}
        for value, conf, source in candidates:
            value_key = str(value).lower() if isinstance(value, str) else str(value)
            if value_key not in deduplicated or conf > deduplicated[value_key][1]:
                deduplicated[value_key] = (value, conf, source)
        
        candidates = list(deduplicated.values())
        
        # Check multi-image consistency
        if multi_image_data and dotted in multi_image_data:
            consistency_info = multi_image_data[dotted]
            consistency_flags[dotted] = consistency_info
            if consistency_info.get("consistent"):
                candidates = [(c[0], min(0.99, c[1] * 1.1), c[2]) for c in candidates]
        
        # Store all candidates and select best
        if candidates:
            field_candidates[dotted] = candidates
            best_value, best_conf, best_source = max(candidates, key=lambda x: x[1])
            
            if section in merged:
                merged[section][key] = best_value
                merged["metadata"]["confidence_score"][dotted] = round(best_conf, 2)
                merged["metadata"]["sources"][dotted] = best_source
    
    # Store field candidates for UI (ALL OF THEM, for detail)
    safe_candidates = {}
    for dotted, candidates in field_candidates.items():
        # Always provide candidates to keep the UI "Detailed" as requested
        safe_candidates[dotted] = [
            {
                "value": str(c[0]),
                "confidence": round(c[1], 2),
                "source": c[2]
            }
            for c in candidates
        ]
    
    # ── Post-Merge Heuristics (Last Resort) ───────────────────────────────────
    if not merged.get("general_info", {}).get("product_name"):
        brand = merged.get("general_info", {}).get("brand", "")
        lines = [l.strip() for l in (regex_fields.get("_raw_text", "") or "").split('\n') if l.strip()]
        if lines:
            for line in lines[:3]:
                if str(line).lower() not in str(brand).lower() and len(line) > 3:
                    merged["general_info"]["product_name"] = line
                    break
    
    merged["metadata"]["field_candidates"] = safe_candidates
    merged["metadata"]["consistency_flags"] = consistency_flags

    return merged
