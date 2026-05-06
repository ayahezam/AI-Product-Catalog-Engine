"""
ExportConnect — Product ORM model.
All 10 catalogue sections stored as columns with JSON fields for complex data.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, JSON
from sqlalchemy.orm import relationship

from database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Product(Base):
    __tablename__ = "products"

    id = Column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    company_id = Column(String(36), ForeignKey("companies.id"), nullable=False)

    # ── SECTION 1 — General info ──────────────────────────────────────────
    product_name_fr = Column(String(255), nullable=False)
    product_name_en = Column(String(255), nullable=True)
    product_sku = Column(String(100), nullable=False)
    hs_code = Column(String(20), nullable=True)
    brand = Column(String(255), nullable=True)
    country_of_origin = Column(String(100), default="Algeria")

    # ── SECTION 3 — Technical characteristics ─────────────────────────────
    composition = Column(Text, nullable=True)
    dimensions = Column(String(255), nullable=True)
    net_weight = Column(String(100), nullable=True)
    gross_weight = Column(String(100), nullable=True)
    tolerances = Column(String(255), nullable=True)
    applicable_norms = Column(Text, nullable=True)
    shelf_life = Column(String(100), nullable=True)
    storage_conditions = Column(Text, nullable=True)

    # ── SECTION 4 — Quality & compliance ──────────────────────────────────
    quality_norms = Column(Text, nullable=True)
    regulatory_compliance_eu = Column(Text, nullable=True)
    regulatory_compliance_usa = Column(Text, nullable=True)
    regulatory_compliance_other = Column(Text, nullable=True)
    tests_performed = Column(Text, nullable=True)

    # ── SECTION 5 — Certifications ────────────────────────────────────────
    # List of cert objects: {name, certifying_body, status, valid_until, document_path, verified}
    certifications = Column(JSON, nullable=True)

    # ── SECTION 6 — Logistics ─────────────────────────────────────────────
    packaging_type = Column(String(100), nullable=True)
    packaging_description = Column(Text, nullable=True)
    units_per_carton = Column(Integer, nullable=True)
    cartons_per_pallet = Column(Integer, nullable=True)
    cbm_volume = Column(String(50), nullable=True)
    pallet_weight = Column(String(50), nullable=True)
    incoterms_available = Column(JSON, nullable=True)  # ["EXW","FOB","CIF","DAP","DDP"]
    departure_ports = Column(JSON, nullable=True)       # ["Algiers","Oran","Annaba"]

    # ── SECTION 7 — Production & MOQ ──────────────────────────────────────
    monthly_capacity = Column(String(100), nullable=True)
    moq = Column(String(100), nullable=True)
    lead_time_days = Column(String(50), nullable=True)
    volume_flexibility = Column(Text, nullable=True)

    # ── SECTION 8 — Pricing ───────────────────────────────────────────────
    price_currency = Column(String(10), nullable=True)
    price_indicative = Column(String(100), nullable=True)
    payment_conditions = Column(Text, nullable=True)
    volume_discounts = Column(Text, nullable=True)

    # ── SECTION 9 — ESG ───────────────────────────────────────────────────
    raw_material_origin = Column(Text, nullable=True)
    batch_traceability = Column(Text, nullable=True)
    environmental_impact = Column(Text, nullable=True)
    social_commitments = Column(Text, nullable=True)

    # ── SECTION 10 — Contacts ─────────────────────────────────────────────
    commercial_contact_name = Column(String(255), nullable=True)
    commercial_contact_email = Column(String(255), nullable=True)
    commercial_contact_phone = Column(String(50), nullable=True)
    quality_contact_name = Column(String(255), nullable=True)
    quality_contact_email = Column(String(255), nullable=True)

    # ── Product photos ────────────────────────────────────────────────────
    photo_paths = Column(JSON, nullable=True)  # list of file paths, max 5

    # ── Target configuration ──────────────────────────────────────────────
    target_markets = Column(JSON, nullable=True)    # ["EU","Gulf","Africa","UK","Other"]
    target_languages = Column(JSON, nullable=True)  # ["FR","EN"]

    # ── Exporter-provided descriptions (no LLM generation) ────────────────
    description_fr = Column(Text, nullable=True)
    description_en = Column(Text, nullable=True)
    buyer_benefits_fr = Column(JSON, nullable=True)  # list of strings
    buyer_benefits_en = Column(JSON, nullable=True)
    export_arguments_fr = Column(JSON, nullable=True)
    export_arguments_en = Column(JSON, nullable=True)
    esg_statement_fr = Column(Text, nullable=True)
    esg_statement_en = Column(Text, nullable=True)

    # ── Status ────────────────────────────────────────────────────────────
    generation_status = Column(
        String(30),
        default="draft",
        nullable=False,
    )
    # enum: "draft", "processing", "ready_for_review", "validated", "published", "failed"

    compliance_score = Column(Integer, nullable=True)  # 0-100
    compliance_flags = Column(JSON, nullable=True)
    compliance_blocking_issues = Column(JSON, nullable=True)

    pdf_path = Column(String(512), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    # Relationships
    company = relationship("Company", back_populates="products")

    def __repr__(self) -> str:
        return f"<Product(id={self.id}, sku={self.product_sku}, name_fr={self.product_name_fr})>"
