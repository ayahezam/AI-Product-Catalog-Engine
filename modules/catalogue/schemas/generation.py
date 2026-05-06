"""
ExportConnect — Pydantic v2 schemas for generation jobs and validation.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class GenerationRequest(BaseModel):
    """Response returned after dispatching a generation job."""
    job_id: str
    status: str = "queued"
    poll_url: str


class GenerationJobRead(BaseModel):
    """Schema for reading generation job status."""
    model_config = ConfigDict(from_attributes=True)

    job_id: str = Field(alias="id")
    status: str
    progress: int = 0
    current_step: Optional[str] = None
    error_message: Optional[str] = None
    download_url: Optional[str] = None
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ValidateRequest(BaseModel):
    """Schema for human validation of a product."""
    validated_by: str = Field(..., min_length=1)
    notes: Optional[str] = None


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
    redis_connected: bool
    db_connected: bool
