"""Pydantic schemas for audit workpapers and extracted sections."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


class WorkpaperSection(BaseModel):
    """Represents a logical section or page block extracted from a workpaper."""

    section_id: str = Field(..., description="Unique identifier for the section.")
    title: str = Field(..., description="Section heading or label.")
    page_number: int = Field(default=1, ge=1, description="1-based page number.")
    content: str = Field(..., min_length=1, description="Extracted text content.")


class Workpaper(BaseModel):
    """Structured representation of an uploaded financial audit workpaper."""

    document_id: str = Field(..., min_length=1)
    filename: str = Field(..., min_length=1)
    document_type: str = Field(
        ...,
        description="Category such as revenue_recognition, inventory, ar_allowance, leases, ppe, or general.",
    )
    reporting_period: str = Field(
        ..., min_length=1, description="e.g., FY2025, FY2024, Q4 2025."
    )
    client_id: str = Field(
        default="client_acme_corp",
        min_length=1,
        description="Tenant/client identifier for strict data isolation.",
    )
    year_type: Literal["current", "previous"] = Field(
        default="current",
        description="Whether this is a current-year or previous-year workpaper.",
    )
    sections: list[WorkpaperSection] = Field(default_factory=list)
    extracted_content: str = Field(
        default="", description="Full concatenated extracted text."
    )
    page_count: int = Field(default=1, ge=1)
    processing_status: Literal["uploaded", "processed", "failed"] = Field(
        default="processed"
    )
    uploaded_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("client_id")
    @classmethod
    def sanitize_client_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or any(c in cleaned for c in ("/", "\\", "..", ";")):
            raise ValueError("Invalid client_id format.")
        return cleaned


class StandardClause(BaseModel):
    """Structured representation of a GAAP/IFRS accounting standard document."""

    standard_id: str = Field(..., min_length=1)
    filename: str = Field(..., min_length=1)
    framework: Literal["GAAP", "IFRS", "OTHER"] = Field(default="GAAP")
    standard_code: str = Field(
        ..., min_length=1, description="e.g., ASC 606, ASC 842, IFRS 15, IAS 2"
    )
    title: str = Field(..., min_length=1)
    sections: list[WorkpaperSection] = Field(default_factory=list)
    extracted_content: str = Field(default="")
    uploaded_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
