"""
ExportConnect — GenerationJob ORM model.
Tracks async PDF generation task progress and results.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, JSON

from modules.catalogue.models.base_model import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class GenerationJob(Base):
    __tablename__ = "generation_jobs"

    id = Column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    product_id = Column(String(36), ForeignKey("products.id"), nullable=False)

    status = Column(
        String(20),
        default="queued",
        nullable=False,
    )
    # enum: "queued", "processing", "completed", "failed"

    progress = Column(Integer, default=0)        # 0-100
    current_step = Column(String(255), nullable=True)
    error_message = Column(Text, nullable=True)
    result_path = Column(String(512), nullable=True)
    requested_languages = Column(JSON, default=["en"]) # List of lang codes: ["en", "fr", ...]
    multilingual_paths = Column(JSON, default={})  # Structure: {"en": "/path/en.pdf", ...}

    created_at = Column(DateTime(timezone=True), default=_utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        return f"<GenerationJob(id={self.id}, status={self.status}, progress={self.progress}%)>"
