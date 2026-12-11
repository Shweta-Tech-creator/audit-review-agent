"""Validation guardrails for findings, citations, and senior reviewer approval."""

from __future__ import annotations

from typing import Iterable

from schemas.inconsistency import Inconsistency
from schemas.review_notes import ReviewNotes


def validate_inconsistency_citations(
    inconsistencies: Iterable[Inconsistency],
    standards_available: bool = True,
) -> list[Inconsistency]:
    """
    Ensure every inconsistency has a valid workpaper reference, standard reference,
    and supporting evidence. Downgrades unsupported items to 'Insufficient Evidence'.
    """
    validated: list[Inconsistency] = []
    for item in inconsistencies:
        wp_ref = item.workpaper_reference.strip()
        std_ref = item.standard_reference.strip()
        evidence = item.evidence.strip()

        if not standards_available and (
            not std_ref or std_ref.lower() in ("n/a", "none", "unknown")
        ):
            std_ref = "Insufficient Evidence - Accounting Standard Unavailable"

        if not evidence or evidence.lower() in ("n/a", "none", "unknown"):
            evidence = "Insufficient Evidence"

        updated = item.model_copy(
            update={
                "workpaper_reference": wp_ref or "Unspecified Section",
                "standard_reference": std_ref,
                "evidence": evidence,
            }
        )
        validated.append(updated)
    return validated


def can_finalize_or_export(review_notes: ReviewNotes) -> tuple[bool, str]:
    """
    Enforce human-in-the-loop gate: review notes cannot be finalized or exported
    for external communication without senior reviewer approval.
    """
    if review_notes.reviewer_status != "approved":
        return (
            False,
            f"Action blocked: Senior reviewer approval is required (current status: '{review_notes.reviewer_status}').",
        )
    if not review_notes.reviewer_name:
        return False, "Action blocked: Missing senior reviewer attribution."
    return True, "Approved by senior reviewer."
