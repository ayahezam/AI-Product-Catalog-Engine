"""
ExportConnect — Product Version History ORM model.
Stores snapshots of product states before they are edited.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, String, JSON
from sqlalchemy.orm import relationship

from modules.catalogue.models.base_model import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ProductVersion(Base):
    __tablename__ = "product_versions"

    id = Column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    product_id = Column(String(36), ForeignKey("products.id"), nullable=False)
    version_hash = Column(String(64), nullable=False)
    content_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    edited_by = Column(String(100), nullable=True)

    product = relationship("Product", back_populates="versions")

    def __repr__(self) -> str:
        return f"<ProductVersion(product_id={self.product_id}, hash={self.version_hash[:8]})>"
