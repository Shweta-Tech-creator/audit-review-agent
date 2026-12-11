"""Pydantic schemas for structured audit review notes and approval workflow."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field, model_validator

from schemas.inconsistency import Inconsistency, FORBIDDEN_OPINION_PHRASES


class ReviewNotes(BaseModel):
    """Structured review notes produced by the AI workflow for human review."""

    review_id: str = Field(..., min_length=1)
    workpaper_id: str = Field(..., min_length=1)
    client_id: str = Field(default="client_acme_corp", min_length=1)
    reporting_period: str = Field(..., min_length=1)
    summary: str = Field(..., min_length=10)
    missing_information: list[str] = Field(default_factory=list)
    inconsistencies: list[Inconsistency] = Field(default_factory=list)
    standard_references: list[str] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)
    reviewer_status: Literal[
        "pending_approval",
        "approved",
        "rejected",
        "changes_requested",
    ] = Field(default="pending_approval")
    reviewer_name: str | None = Field(default=None)
    reviewer_comments: str | None = Field(default=None)
    reviewed_at: datetime | None = Field(default=None)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @model_validator(mode="after")
    def enforce_no_autonomous_opinion(self) -> "ReviewNotes":
        lower_summary = self.summary.lower()
        for phrase in FORBIDDEN_OPINION_PHRASES:
            if phrase in lower_summary:
                raise ValueError(
                    f"ReviewNotes summary cannot issue an audit opinion ('{phrase}')."
                )
        if self.reviewer_status in ("approved", "rejected", "changes_requested"):
            if not self.reviewer_name or not self.reviewer_name.strip():
                raise ValueError(
                    "Senior reviewer name is required to approve, reject, or request changes."
                )
        return self
