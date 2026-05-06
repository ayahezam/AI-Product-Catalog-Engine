"""
ExportConnect — Pydantic v2 schemas for Company.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class CompanyCreate(BaseModel):
    """Schema for creating a new company."""
    name: str = Field(..., min_length=1, max_length=255)
    logo_path: Optional[str] = None
    country: str = Field(default="Algeria", max_length=100)
    tagline: Optional[str] = Field(default=None, max_length=500)
    history: Optional[str] = None
    main_activity: Optional[str] = Field(default=None, max_length=255)
    export_years: Optional[int] = Field(default=None, ge=0)
    served_markets: Optional[list[str]] = None
    industrial_capacity: Optional[str] = None
    quality_vision: Optional[str] = None
    esg_commitments: Optional[str] = None


class CompanyUpdate(BaseModel):
    """Schema for partially updating a company."""
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    logo_path: Optional[str] = None
    country: Optional[str] = Field(default=None, max_length=100)
    tagline: Optional[str] = Field(default=None, max_length=500)
    history: Optional[str] = None
    main_activity: Optional[str] = Field(default=None, max_length=255)
    export_years: Optional[int] = Field(default=None, ge=0)
    served_markets: Optional[list[str]] = None
    industrial_capacity: Optional[str] = None
    quality_vision: Optional[str] = None
    esg_commitments: Optional[str] = None


class CompanyRead(BaseModel):
    """Schema for reading company data."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    logo_path: Optional[str] = None
    country: str
    tagline: Optional[str] = None
    history: Optional[str] = None
    main_activity: Optional[str] = None
    export_years: Optional[int] = None
    served_markets: Optional[list[str]] = None
    industrial_capacity: Optional[str] = None
    quality_vision: Optional[str] = None
    esg_commitments: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
