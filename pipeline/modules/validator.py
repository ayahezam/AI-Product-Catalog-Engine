"""
Validation module.
Adds per-field confidence scores, domain validation, and cross-field consistency checks.
"""
import re
import logging

logger = logging.getLogger(__name__)

_REQUIRED_FIELDS = [
    ("general_info", "product_name"),
    ("general_info", "brand"),
    ("general_info", "origin"),
    ("general_info", "hs_code"),
    ("technical_specs", "ingredients"),
    ("technical_specs", "net_weight"),
    ("pricing", "price"),
    ("pricing", "MOQ"),
    ("pricing", "incoterms"),
    ("logistics", "packaging"),
    ("contacts", "email"),
]


# ── Domain Validation Helpers ──────────────────────────────────────────────────

def _parse_weight(weight_str: str) -> float | None:
    """Parse weight string (with units) to grams. Returns None if invalid."""
    if not weight_str:
        return None
    
    weight_str = str(weight_str).strip().lower()
    
    # Extract number
    match = re.search(r'([\d.,]+)', weight_str)
    if not match:
        return None
    
    try:
        value = float(match.group(1).replace(',', '.'))
    except ValueError:
        return None
    
    # Determine unit and convert to grams
    if 'kg' in weight_str or 'k' in weight_str:
        return value * 1000
    elif 'g' in weight_str or 'gr' in weight_str:
        return value
    elif 'lb' in weight_str or 'lbs' in weight_str:
        return value * 453.6
    elif 'oz' in weight_str:
        return value * 28.35
    elif 'ml' in weight_str or 'cc' in weight_str:
        return value  # Approximate as grams for liquid
    elif 'l' in weight_str or 'liter' in weight_str:
        return value * 1000
    elif 'cl' in weight_str or 'centiliter' in weight_str:
        return value * 10
    else:
        return value  # Assume grams if no unit


def _validate_email(email: str) -> bool:
    """Simple email validation."""
    if not email:
        return False
    return bool(re.match(r"^[\w.\-+]+@[\w.\-]+\.[a-zA-Z]{2,}$", email))


def _validate_hs_code(hs_code: str) -> bool:
    """HS Code should be 6-10 digits (with optional dots)."""
    if not hs_code:
        return False
    clean = hs_code.replace(".", "").replace(" ", "")
    return bool(re.match(r"^\d{6,10}$", clean))


def _validate_price(price_str: str) -> bool:
    """Price should be between 0.01 and 100,000."""
    try:
        price = float(re.search(r"[\d.,]+", str(price_str)).group(0).replace(",", "."))
        return 0.01 <= price <= 100000
    except (ValueError, AttributeError):
        return False


def _validate_phone(phone: str) -> bool:
    """Phone should have at least 7 digits."""
    if not phone:
        return False
    digits = len(re.findall(r'\d', str(phone)))
    return digits >= 7


def _validate_website(website: str) -> bool:
    """Website should have domain and TLD."""
    if not website:
        return False
    # Should have at least one dot
    if '.' not in str(website):
        return False
    # Remove protocol if present
    clean = str(website).replace('https://', '').replace('http://', '').replace('www.', '')
    # Should have at least 3 chars before and after dot
    parts = clean.split('.')
    return all(len(p) > 0 for p in parts) and len(parts) >= 2


def _validate_field_value(field_path: str, value: str | list | int | float) -> bool:
    """
    Apply domain-specific validation rules.
    Returns True if valid, False if suspicious/invalid.
    """
    if not value or value == "" or value == []:
        return True  # Empty is okay, not invalid
    
    section, key = field_path.split(".")
    value_str = str(value).strip()
    
    validators = {
        "general_info.hs_code": _validate_hs_code,
        "contacts.email": _validate_email,
        "contacts.phone": _validate_phone,
        "contacts.website": _validate_website,
        "technical_specs.net_weight": lambda v: _parse_weight(v) is not None and 1 < _parse_weight(v) < 100000,
        "pricing.price": _validate_price,
        "pricing.MOQ": lambda v: bool(re.search(r"\d+", str(v))),
        "general_info.product_name": lambda v: len(str(v)) > 2 and len(str(v)) < 200,
    }
    
    if field_path in validators:
        try:
            return validators[field_path](value_str)
        except Exception as exc:
            logger.warning(f"Validation check failed for {field_path}: {exc}")
            return False
    
    return True  # No specific validator = accept


def _apply_domain_validation(merged: dict) -> dict:
    """
    Apply domain validation to all fields.
    Reduce confidence for fields that fail validation.
    """
    confidence_scores = merged["metadata"].get("confidence_score", {})
    
    for dotted_field, conf in list(confidence_scores.items()):
        section, key = dotted_field.split(".")
        value = merged.get(section, {}).get(key)
        
        if not _validate_field_value(dotted_field, value):
            logger.warning(f"Domain validation failed for {dotted_field}: {value}")
            # Reduce confidence for invalid values
            confidence_scores[dotted_field] = max(0.1, conf * 0.3)
    
    return merged


# ── Cross-Field Validation ──────────────────────────────────────────────────────

def _validate_cross_fields(merged: dict) -> dict:
    """
    Check field relationships for logical consistency (bidirectional).
    Reduce confidence for orphaned or inconsistent fields.
    """
    confidence_scores = merged["metadata"].get("confidence_score", {})
    
    # ── Bidirectional: Dimensions ↔ Net Weight ──────────────────────────────
    has_dims = bool(merged.get("technical_specs", {}).get("dimensions"))
    has_weight = bool(merged.get("technical_specs", {}).get("net_weight"))
    
    if has_dims and not has_weight:
        logger.warning("Dimensions found but no weight — reducing confidence")
        if "technical_specs.dimensions" in confidence_scores:
            confidence_scores["technical_specs.dimensions"] *= 0.75
    
    if has_weight and not has_dims:
        logger.warning("Weight found but no dimensions — reducing confidence")
        if "technical_specs.net_weight" in confidence_scores:
            confidence_scores["technical_specs.net_weight"] *= 0.75
    
    # ── Bidirectional: Ingredients ↔ Storage Conditions ────────────────────
    has_ingredients = bool(merged.get("technical_specs", {}).get("ingredients"))
    has_storage = bool(merged.get("technical_specs", {}).get("storage_conditions"))
    
    if has_ingredients and not has_storage:
        logger.warning("Ingredients found but no storage conditions — reducing confidence")
        if "technical_specs.ingredients" in confidence_scores:
            confidence_scores["technical_specs.ingredients"] *= 0.85
    
    if has_storage and not has_ingredients:
        logger.warning("Storage conditions found but no ingredients — reducing confidence")
        if "technical_specs.storage_conditions" in confidence_scores:
            confidence_scores["technical_specs.storage_conditions"] *= 0.85
    
    # ── Bidirectional: Pricing fields (Price ↔ MOQ ↔ Incoterms) ──────────────
    has_price = bool(merged.get("pricing", {}).get("price"))
    has_moq = bool(merged.get("pricing", {}).get("MOQ"))
    has_incoterms = bool(merged.get("pricing", {}).get("incoterms"))
    has_currency = bool(merged.get("pricing", {}).get("currency"))
    
    pricing_fields_count = sum([has_price, has_moq, has_incoterms])
    
    if pricing_fields_count > 0:
        # If any pricing info exists, expect others too
        if has_price and not has_moq:
            logger.warning("Price found but no MOQ — pricing incomplete")
        if has_moq and not has_price:
            logger.warning("MOQ found but no price — pricing incomplete")
        if has_price and not has_currency:
            logger.warning("Price found but no currency — reducing confidence")
            if "pricing.price" in confidence_scores:
                confidence_scores["pricing.price"] *= 0.9
        
        # Reduce all partial pricing fields
        if pricing_fields_count < 3:
            for field in ["pricing.price", "pricing.MOQ", "pricing.incoterms"]:
                if field in confidence_scores and merged.get("pricing", {}).get(field.split(".")[1]):
                    confidence_scores[field] *= 0.85
    
    # ── Bidirectional: Contact Information ────────────────────────────────────
    has_email = bool(merged.get("contacts", {}).get("email"))
    has_phone = bool(merged.get("contacts", {}).get("phone"))
    has_website = bool(merged.get("contacts", {}).get("website"))
    has_brand = bool(merged.get("general_info", {}).get("brand"))
    
    contact_fields = sum([has_email, has_phone, has_website])
    
    # If brand exists, should have at least one contact method
    if has_brand and contact_fields == 0:
        logger.warning("Brand found but no contact information")
        if "general_info.brand" in confidence_scores:
            confidence_scores["general_info.brand"] *= 0.8
    
    # If contact info exists, encourage completing it
    if contact_fields > 0 and contact_fields < 2:
        logger.warning(f"Incomplete contact info ({contact_fields}/3 fields)")
        # Slightly reduce confidence of isolated contact field
        for field in ["contacts.email", "contacts.phone", "contacts.website"]:
            if field in confidence_scores and merged.get("contacts", {}).get(field.split(".")[1]):
                confidence_scores[field] *= 0.95
    
    # If no brand and no contact info, but have email/phone → suggest brand is business product
    if not has_brand and (has_email or has_phone):
        logger.warning("Contact info found but no brand — product may be business-related")
    
    return merged


def validate_and_score(merged: dict) -> dict:
    """
    Apply domain validation, cross-field validation, and scoring.
    Returns the same dict (mutated in-place).
    """
    # Apply domain-specific validation rules
    merged = _apply_domain_validation(merged)
    
    # Apply cross-field relationship checks (bidirectional)
    merged = _validate_cross_fields(merged)
    
    # Detect missing required fields
    missing: list[str] = []
    for section, key in _REQUIRED_FIELDS:
        value = merged.get(section, {}).get(key)
        if not value or value == []:
            missing.append(f"{section}.{key}")

    merged["metadata"]["missing_fields"] = missing

    # Overall confidence = average of all per-field scores (0 if none extracted)
    scores = merged["metadata"].get("confidence_score", {})
    if scores:
        merged["metadata"]["overall_confidence"] = round(
            sum(scores.values()) / len(scores), 2
        )
    else:
        merged["metadata"]["overall_confidence"] = 0.0

    # Flag AI-generated fields so the UI can show a warning
    merged["metadata"]["ai_fields"] = [
        dotted
        for dotted, src in merged["metadata"].get("sources", {}).items()
        if src == "ai"
    ]

    return merged
