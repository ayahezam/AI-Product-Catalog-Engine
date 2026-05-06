"""
ExportConnect — Pydantic v2 schemas for Product.
"""

import json
import re
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CertificationItem(BaseModel):
    """Single certification entry."""
    name: str
    certifying_body: Optional[str] = None
    status: Optional[str] = None
    valid_until: Optional[str] = None
    document_path: Optional[str] = None
    verified: bool = False


# ── Shared Validators Mixin ──────────────────────────────────────────────

class _ProductValidatorsMixin:
    """Field validators shared between ProductCreate and ProductUpdate."""

    @field_validator('moq', mode='before')
    @classmethod
    def validate_moq(cls, v):
        if v is None:
            return v
        try:
            val = float(str(v).replace(',', '.'))
            if val <= 0:
                raise ValueError("MOQ must be a positive number")
        except (ValueError, TypeError):
            pass  # non-numeric strings like "500 units" are allowed
        return str(v)

    @field_validator('lead_time_days', mode='before')
    @classmethod
    def validate_lead_time(cls, v):
        if v is None:
            return v
        try:
            val = float(str(v).split('-')[0].strip())
            if val <= 0:
                raise ValueError("Lead time must be positive")
        except (ValueError, TypeError):
            pass
        return str(v) if v else v

    @field_validator('hs_code', mode='before')
    @classmethod
    def validate_hs_code(cls, v):
        if v is None:
            return v
        digits = re.sub(r'[^\d]', '', str(v))
        if len(digits) > 0 and (len(digits) < 4 or len(digits) > 10):
            raise ValueError(f"HS code must be 4–10 digits, got {len(digits)}")
        return str(v)

    @field_validator('certifications', mode='before')
    @classmethod
    def validate_certifications(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except json.JSONDecodeError:
                return []
        if not isinstance(v, list):
            return []
        return [c for c in v if isinstance(c, dict) and c.get('name')]

    @field_validator('incoterms_available', mode='before')
    @classmethod
    def validate_incoterms(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except Exception:
                v = [v]
        return v if isinstance(v, list) else [v]


class ProductCreate(_ProductValidatorsMixin, BaseModel):
    """Schema for creating a product — all 10 catalogue sections."""

    company_id: str

    # Section 1 — General info
    product_name_fr: str = Field(..., min_length=1, max_length=255)
    product_name_en: Optional[str] = Field(default=None, max_length=255)
    product_sku: str = Field(..., min_length=1, max_length=100)
    hs_code: Optional[str] = Field(default=None, max_length=20)
    brand: Optional[str] = Field(default=None, max_length=255)
    country_of_origin: str = Field(default="Algeria", max_length=100)

    # Section 3 — Technical characteristics
    composition: Optional[str] = None
    dimensions: Optional[str] = None
    net_weight: Optional[str] = None
    gross_weight: Optional[str] = None
    tolerances: Optional[str] = None
    applicable_norms: Optional[str] = None
    shelf_life: Optional[str] = None
    storage_conditions: Optional[str] = None

    # Section 4 — Quality & compliance
    quality_norms: Optional[str] = None
    regulatory_compliance_eu: Optional[str] = None
    regulatory_compliance_usa: Optional[str] = None
    regulatory_compliance_other: Optional[str] = None
    tests_performed: Optional[str] = None

    # Section 5 — Certifications
    certifications: Optional[list[CertificationItem]] = None

    # Section 6 — Logistics
    packaging_type: Optional[str] = None
    packaging_description: Optional[str] = None
    units_per_carton: Optional[int] = None
    cartons_per_pallet: Optional[int] = None
    cbm_volume: Optional[str] = None
    pallet_weight: Optional[str] = None
    incoterms_available: Optional[list[str]] = None
    departure_ports: Optional[list[str]] = None

    # Section 7 — Production & MOQ
    monthly_capacity: Optional[str] = None
    moq: Optional[str] = None
    lead_time_days: Optional[str] = None
    volume_flexibility: Optional[str] = None

    # Section 8 — Pricing
    price_currency: Optional[str] = None
    price_indicative: Optional[str] = None
    payment_conditions: Optional[str] = None
    volume_discounts: Optional[str] = None

    # Section 9 — ESG
    raw_material_origin: Optional[str] = None
    batch_traceability: Optional[str] = None
    environmental_impact: Optional[str] = None
    social_commitments: Optional[str] = None

    # Section 10 — Contacts
    commercial_contact_name: Optional[str] = None
    commercial_contact_email: Optional[str] = None
    commercial_contact_phone: Optional[str] = None
    quality_contact_name: Optional[str] = None
    quality_contact_email: Optional[str] = None

    # Photos
    photo_paths: Optional[list[str]] = None

    # Target config
    target_markets: Optional[list[str]] = None
    target_languages: Optional[list[str]] = None

    # Exporter-provided descriptions
    description_fr: Optional[str] = None
    description_en: Optional[str] = None
    buyer_benefits_fr: Optional[list[str]] = None
    buyer_benefits_en: Optional[list[str]] = None
    export_arguments_fr: Optional[list[str]] = None
    export_arguments_en: Optional[list[str]] = None
    esg_statement_fr: Optional[str] = None
    esg_statement_en: Optional[str] = None


class ProductUpdate(_ProductValidatorsMixin, BaseModel):
    """Schema for partially updating a product."""
    product_name_fr: Optional[str] = Field(default=None, min_length=1, max_length=255)
    product_name_en: Optional[str] = None
    product_sku: Optional[str] = None
    hs_code: Optional[str] = None
    brand: Optional[str] = None
    country_of_origin: Optional[str] = None

    composition: Optional[str] = None
    dimensions: Optional[str] = None
    net_weight: Optional[str] = None
    gross_weight: Optional[str] = None
    tolerances: Optional[str] = None
    applicable_norms: Optional[str] = None
    shelf_life: Optional[str] = None
    storage_conditions: Optional[str] = None

    quality_norms: Optional[str] = None
    regulatory_compliance_eu: Optional[str] = None
    regulatory_compliance_usa: Optional[str] = None
    regulatory_compliance_other: Optional[str] = None
    tests_performed: Optional[str] = None

    certifications: Optional[list[CertificationItem]] = None

    packaging_type: Optional[str] = None
    packaging_description: Optional[str] = None
    units_per_carton: Optional[int] = None
    cartons_per_pallet: Optional[int] = None
    cbm_volume: Optional[str] = None
    pallet_weight: Optional[str] = None
    incoterms_available: Optional[list[str]] = None
    departure_ports: Optional[list[str]] = None

    monthly_capacity: Optional[str] = None
    moq: Optional[str] = None
    lead_time_days: Optional[str] = None
    volume_flexibility: Optional[str] = None

    price_currency: Optional[str] = None
    price_indicative: Optional[str] = None
    payment_conditions: Optional[str] = None
    volume_discounts: Optional[str] = None

    raw_material_origin: Optional[str] = None
    batch_traceability: Optional[str] = None
    environmental_impact: Optional[str] = None
    social_commitments: Optional[str] = None

    commercial_contact_name: Optional[str] = None
    commercial_contact_email: Optional[str] = None
    commercial_contact_phone: Optional[str] = None
    quality_contact_name: Optional[str] = None
    quality_contact_email: Optional[str] = None

    photo_paths: Optional[list[str]] = None
    target_markets: Optional[list[str]] = None
    target_languages: Optional[list[str]] = None

    description_fr: Optional[str] = None
    description_en: Optional[str] = None
    buyer_benefits_fr: Optional[list[str]] = None
    buyer_benefits_en: Optional[list[str]] = None
    export_arguments_fr: Optional[list[str]] = None
    export_arguments_en: Optional[list[str]] = None
    esg_statement_fr: Optional[str] = None
    esg_statement_en: Optional[str] = None


class ProductPublicRead(BaseModel):
    """Public-safe schema — excludes all sensitive business fields."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    company_id: str

    product_name_fr: str
    product_name_en: Optional[str] = None
    product_sku: str
    hs_code: Optional[str] = None
    brand: Optional[str] = None
    country_of_origin: str

    composition: Optional[str] = None
    dimensions: Optional[str] = None
    net_weight: Optional[str] = None
    gross_weight: Optional[str] = None
    tolerances: Optional[str] = None
    applicable_norms: Optional[str] = None
    shelf_life: Optional[str] = None
    storage_conditions: Optional[str] = None

    quality_norms: Optional[str] = None
    regulatory_compliance_eu: Optional[str] = None
    regulatory_compliance_usa: Optional[str] = None
    regulatory_compliance_other: Optional[str] = None
    tests_performed: Optional[str] = None

    certifications: Optional[list[CertificationItem]] = None

    packaging_type: Optional[str] = None
    packaging_description: Optional[str] = None
    units_per_carton: Optional[int] = None
    cartons_per_pallet: Optional[int] = None
    cbm_volume: Optional[str] = None
    pallet_weight: Optional[str] = None
    incoterms_available: Optional[list[str]] = None
    departure_ports: Optional[list[str]] = None

    raw_material_origin: Optional[str] = None
    batch_traceability: Optional[str] = None
    environmental_impact: Optional[str] = None
    social_commitments: Optional[str] = None

    commercial_contact_name: Optional[str] = None
    quality_contact_name: Optional[str] = None

    photo_paths: Optional[list[str]] = None
    target_markets: Optional[list[str]] = None
    target_languages: Optional[list[str]] = None

    description_fr: Optional[str] = None
    description_en: Optional[str] = None
    buyer_benefits_fr: Optional[list[str]] = None
    buyer_benefits_en: Optional[list[str]] = None
    export_arguments_fr: Optional[list[str]] = None
    export_arguments_en: Optional[list[str]] = None
    esg_statement_fr: Optional[str] = None
    esg_statement_en: Optional[str] = None

    generation_status: str
    compliance_score: Optional[int] = None
    compliance_flags: Optional[list[str]] = None

    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ProductPrivateRead(ProductPublicRead):
    """Full schema — for authenticated internal use only. Includes sensitive fields."""

    monthly_capacity: Optional[str] = None
    moq: Optional[str] = None
    lead_time_days: Optional[str] = None
    volume_flexibility: Optional[str] = None

    price_currency: Optional[str] = None
    price_indicative: Optional[str] = None
    payment_conditions: Optional[str] = None
    volume_discounts: Optional[str] = None

    commercial_contact_email: Optional[str] = None
    commercial_contact_phone: Optional[str] = None
    quality_contact_email: Optional[str] = None

    compliance_blocking_issues: Optional[list[str]] = None
    pdf_path: Optional[str] = None


# Backward compatibility alias
ProductRead = ProductPrivateRead
