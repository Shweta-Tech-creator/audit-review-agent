"""Pydantic schemas for audit inconsistencies and evidence validation."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, model_validator

FORBIDDEN_OPINION_PHRASES = (
    "we issue an unqualified opinion",
    "unqualified audit opinion",
    "qualified audit opinion",
    "adverse audit opinion",
    "disclaimer of opinion",
    "financial statements present fairly, in all material respects",
    "audit opinion is hereby issued",
)


class Inconsistency(BaseModel):
    """Represents a single evidence-backed finding or inconsistency."""

    issue_id: str = Field(..., min_length=1)
    issue_type: Literal[
        "completeness_gap",
        "standards_non_compliance",
        "prior_year_variance",
        "calculation_or_tie_out_error",
        "insufficient_evidence",
        "prompt_injection_alert",
    ]
    description: str = Field(..., min_length=5)
    severity: Literal["high", "medium", "low", "info"]
    workpaper_reference: str = Field(
        ...,
        min_length=2,
        description="Specific page and section in the workpaper, e.g. 'Page 2, Section 3: Revenue Cutoff'.",
    )
    standard_reference: str = Field(
        ...,
        min_length=2,
        description="Cited GAAP/IFRS clause or 'Insufficient Evidence - Standard Unavailable'.",
    )
    evidence: str = Field(
        ...,
        min_length=2,
        description="Direct verbatim or factual quote from the workpaper/prior-year/standard, or 'Insufficient Evidence'.",
    )
    suggested_question: str = Field(
        ...,
        min_length=5,
        description="Actionable follow-up question for the preparer or senior reviewer.",
    )

    @model_validator(mode="after")
    def validate_evidence_and_guardrails(self) -> "Inconsistency":
        combined_text = (
            f"{self.description} {self.evidence} {self.suggested_question}"
        ).lower()
        for phrase in FORBIDDEN_OPINION_PHRASES:
            if phrase in combined_text:
                raise ValueError(
                    f"Autonomous audit opinion language is prohibited: '{phrase}'."
                )

        if not self.workpaper_reference.strip():
            raise ValueError(
                "Every inconsistency must cite a workpaper_reference."
            )
        if not self.standard_reference.strip():
            raise ValueError(
                "Every inconsistency must cite a standard_reference or state 'Insufficient Evidence'."
            )
        if not self.evidence.strip():
            raise ValueError(
                "Every inconsistency must include supporting evidence or state 'Insufficient Evidence'."
            )
        return self
