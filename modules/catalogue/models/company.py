"""
ExportConnect — Company ORM model.
Represents an Algerian exporter company with profile information.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text, JSON
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import relationship

from modules.catalogue.models.base_model import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Company(Base):
    __tablename__ = "companies"

    id = Column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    name = Column(String(255), nullable=False)
    logo_path = Column(String(512), nullable=True)
    country = Column(String(100), default="Algeria")
    tagline = Column(String(500), nullable=True)
    history = Column(Text, nullable=True)
    main_activity = Column(String(255), nullable=True)
    export_years = Column(Integer, nullable=True)
    served_markets = Column(JSON, nullable=True)  # list of strings: ["EU","Gulf","Africa"]
    industrial_capacity = Column(Text, nullable=True)
    quality_vision = Column(Text, nullable=True)
    esg_commitments = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    # Relationships
    products = relationship("Product", back_populates="company", lazy="selectin")

    def __repr__(self) -> str:
        return f"<Company(id={self.id}, name={self.name})>"
