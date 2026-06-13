"""
ExportConnect — Product ORM model.
All 10 catalogue sections stored as columns with JSON fields for complex data.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, JSON, LargeBinary
from sqlalchemy.orm import relationship

from modules.catalogue.models.base_model import Base
from modules.catalogue.services.encryption import encrypt, decrypt
from config import get_settings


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
    expiry_date = Column(String(100), nullable=True)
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

    # ── SECTION 7 — Production & MOQ (Encrypted) ──────────────────────────
    monthly_capacity_enc = Column(LargeBinary, nullable=True)
    moq_enc = Column(LargeBinary, nullable=True)
    lead_time_days_enc = Column(LargeBinary, nullable=True)
    volume_flexibility_enc = Column(LargeBinary, nullable=True)

    @property
    def monthly_capacity(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.monthly_capacity_enc.decode() if self.monthly_capacity_enc else None
        return decrypt(self.monthly_capacity_enc, settings.FERNET_KEY)

    @monthly_capacity.setter
    def monthly_capacity(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.monthly_capacity_enc = value.encode() if value else None
        else:
            self.monthly_capacity_enc = encrypt(value, settings.FERNET_KEY)

    @property
    def moq(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.moq_enc.decode() if self.moq_enc else None
        return decrypt(self.moq_enc, settings.FERNET_KEY)

    @moq.setter
    def moq(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.moq_enc = value.encode() if value else None
        else:
            self.moq_enc = encrypt(value, settings.FERNET_KEY)

    @property
    def lead_time_days(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.lead_time_days_enc.decode() if self.lead_time_days_enc else None
        return decrypt(self.lead_time_days_enc, settings.FERNET_KEY)

    @lead_time_days.setter
    def lead_time_days(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.lead_time_days_enc = value.encode() if value else None
        else:
            self.lead_time_days_enc = encrypt(value, settings.FERNET_KEY)

    @property
    def volume_flexibility(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.volume_flexibility_enc.decode() if self.volume_flexibility_enc else None
        return decrypt(self.volume_flexibility_enc, settings.FERNET_KEY)

    @volume_flexibility.setter
    def volume_flexibility(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.volume_flexibility_enc = value.encode() if value else None
        else:
            self.volume_flexibility_enc = encrypt(value, settings.FERNET_KEY)

    # ── SECTION 8 — Pricing (Encrypted) ───────────────────────────────────
    price_currency_enc = Column(LargeBinary, nullable=True)
    price_indicative_enc = Column(LargeBinary, nullable=True)
    payment_conditions_enc = Column(LargeBinary, nullable=True)
    volume_discounts_enc = Column(LargeBinary, nullable=True)

    @property
    def price_currency(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.price_currency_enc.decode() if self.price_currency_enc else None
        return decrypt(self.price_currency_enc, settings.FERNET_KEY)

    @price_currency.setter
    def price_currency(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.price_currency_enc = value.encode() if value else None
        else:
            self.price_currency_enc = encrypt(value, settings.FERNET_KEY)

    @property
    def price_indicative(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.price_indicative_enc.decode() if self.price_indicative_enc else None
        return decrypt(self.price_indicative_enc, settings.FERNET_KEY)

    @price_indicative.setter
    def price_indicative(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.price_indicative_enc = value.encode() if value else None
        else:
            self.price_indicative_enc = encrypt(value, settings.FERNET_KEY)

    @property
    def payment_conditions(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.payment_conditions_enc.decode() if self.payment_conditions_enc else None
        return decrypt(self.payment_conditions_enc, settings.FERNET_KEY)

    @payment_conditions.setter
    def payment_conditions(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.payment_conditions_enc = value.encode() if value else None
        else:
            self.payment_conditions_enc = encrypt(value, settings.FERNET_KEY)

    @property
    def volume_discounts(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.volume_discounts_enc.decode() if self.volume_discounts_enc else None
        return decrypt(self.volume_discounts_enc, settings.FERNET_KEY)

    @volume_discounts.setter
    def volume_discounts(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.volume_discounts_enc = value.encode() if value else None
        else:
            self.volume_discounts_enc = encrypt(value, settings.FERNET_KEY)

    # ── SECTION 9 — ESG ───────────────────────────────────────────────────
    raw_material_origin = Column(Text, nullable=True)
    batch_traceability = Column(Text, nullable=True)
    environmental_impact = Column(Text, nullable=True)
    social_commitments = Column(Text, nullable=True)

    # ── SECTION 10 — Contacts ─────────────────────────────────────────────
    commercial_contact_name = Column(String(255), nullable=True)
    quality_contact_name = Column(String(255), nullable=True)
    
    commercial_contact_email_enc = Column(LargeBinary, nullable=True)
    commercial_contact_phone_enc = Column(LargeBinary, nullable=True)
    quality_contact_email_enc = Column(LargeBinary, nullable=True)
    quality_contact_phone_enc = Column(LargeBinary, nullable=True)

    @property
    def commercial_contact_email(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.commercial_contact_email_enc.decode() if self.commercial_contact_email_enc else None
        return decrypt(self.commercial_contact_email_enc, settings.FERNET_KEY)

    @commercial_contact_email.setter
    def commercial_contact_email(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.commercial_contact_email_enc = value.encode() if value else None
        else:
            self.commercial_contact_email_enc = encrypt(value, settings.FERNET_KEY)

    @property
    def commercial_contact_phone(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.commercial_contact_phone_enc.decode() if self.commercial_contact_phone_enc else None
        return decrypt(self.commercial_contact_phone_enc, settings.FERNET_KEY)

    @commercial_contact_phone.setter
    def commercial_contact_phone(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.commercial_contact_phone_enc = value.encode() if value else None
        else:
            self.commercial_contact_phone_enc = encrypt(value, settings.FERNET_KEY)

    @property
    def quality_contact_email(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.quality_contact_email_enc.decode() if self.quality_contact_email_enc else None
        return decrypt(self.quality_contact_email_enc, settings.FERNET_KEY)

    @quality_contact_email.setter
    def quality_contact_email(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.quality_contact_email_enc = value.encode() if value else None
        else:
            self.quality_contact_email_enc = encrypt(value, settings.FERNET_KEY)

    @property
    def quality_contact_phone(self) -> str | None:
        settings = get_settings()
        if not settings.FERNET_KEY: return self.quality_contact_phone_enc.decode() if self.quality_contact_phone_enc else None
        return decrypt(self.quality_contact_phone_enc, settings.FERNET_KEY)

    @quality_contact_phone.setter
    def quality_contact_phone(self, value: str | None):
        settings = get_settings()
        if not settings.FERNET_KEY:
            self.quality_contact_phone_enc = value.encode() if value else None
        else:
            self.quality_contact_phone_enc = encrypt(value, settings.FERNET_KEY)

    # ── Product photos ────────────────────────────────────────────────────
    photo_paths = Column(JSON, nullable=True)  # list of file paths, max 5

    # ── Target configuration ──────────────────────────────────────────────
    target_markets = Column(JSON, nullable=True)    # ["EU","Gulf","Africa","UK","Other"]
    target_languages = Column(JSON, nullable=True)  # ["FR","EN"]

    # ── Exporter-provided descriptions (no LLM generation) ────────────────
    source_language = Column(String(10), nullable=True, default="fr")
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
    generation_jobs = relationship("GenerationJob", backref="product", cascade="all, delete-orphan")
    versions = relationship("ProductVersion", back_populates="product", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Product(id={self.id}, sku={self.product_sku}, name_fr={self.product_name_fr})>"
