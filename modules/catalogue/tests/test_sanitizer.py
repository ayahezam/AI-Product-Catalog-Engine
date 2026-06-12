"""
ExportConnect — Tests for the sanitizer module.
Verifies that sensitive fields are NEVER passed to LLM context.
"""

import json
import pytest


def test_sensitive_fields_never_reach_llm_context():
    """Verify that price, MOQ, and contact emails are stripped before AI processing."""
    from modules.catalogue.services.sanitizer import build_safe_prompt_context

    product = {
        "product_name_fr": "Test Product",
        "product_sku": "TEST-001",
        "moq": "500 units",
        "price_indicative": "€4.20",
        "commercial_contact_email": "secret@company.com",
        "commercial_contact_phone": "+213 555 123 456",
        "quality_contact_email": "quality@company.com",
        "composition": "100% durum wheat",
        "monthly_capacity": "10,000 units",
        "lead_time_days": "14 days",
        "volume_flexibility": "Flexible",
        "price_currency": "EUR",
        "payment_conditions": "30% advance",
        "volume_discounts": "5% on 1000+",
    }

    safe = build_safe_prompt_context(product)

    # Sensitive fields must NOT be in the safe context
    assert "moq" not in safe
    assert "price_indicative" not in safe
    assert "commercial_contact_email" not in safe
    assert "commercial_contact_phone" not in safe
    assert "quality_contact_email" not in safe
    assert "monthly_capacity" not in safe
    assert "lead_time_days" not in safe
    assert "volume_flexibility" not in safe
    assert "price_currency" not in safe
    assert "payment_conditions" not in safe
    assert "volume_discounts" not in safe

    # Non-sensitive fields MUST remain
    assert "composition" in safe
    assert safe["composition"] == "100% durum wheat"

    # Verify actual values don't appear in serialized output
    safe_str = json.dumps(safe)
    assert "500 units" not in safe_str
    assert "€4.20" not in safe_str
    assert "secret@company.com" not in safe_str
    assert "+213 555 123 456" not in safe_str


def test_safe_context_preserves_public_fields():
    """Verify that non-sensitive product data passes through correctly."""
    from modules.catalogue.services.sanitizer import build_safe_prompt_context

    product = {
        "product_name_fr": "Couscous Moyen",
        "product_name_en": "Medium Couscous",
        "product_sku": "CCS-001",
        "brand": "El Mordjene",
        "country_of_origin": "Algeria",
        "composition": "100% durum wheat semolina",
        "hs_code": "190220",
        "certifications": [{"name": "ISO 22000:2018"}],
    }

    safe = build_safe_prompt_context(product)

    assert safe["product_name_fr"] == "Couscous Moyen"
    assert safe["product_name_en"] == "Medium Couscous"
    assert safe["brand"] == "El Mordjene"
    assert safe["composition"] == "100% durum wheat semolina"


def test_encrypted_column_names_also_stripped():
    """Verify that _enc suffixed column names are also stripped."""
    from modules.catalogue.services.sanitizer import build_safe_prompt_context

    product = {
        "product_name_fr": "Test",
        "product_sku": "T-001",
        "moq_enc": b"encrypted_bytes",
        "price_indicative_enc": b"encrypted_bytes",
        "commercial_contact_email_enc": b"encrypted_bytes",
        "composition": "wheat",
    }

    safe = build_safe_prompt_context(product)

    assert "moq_enc" not in safe
    assert "price_indicative_enc" not in safe
    assert "commercial_contact_email_enc" not in safe
    assert "composition" in safe
