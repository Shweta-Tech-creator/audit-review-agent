"""Synthesis, inconsistency identification, and review notes drafting agent."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from agents.state import AuditReviewState
from guardrails.audit_logger import audit_logger
from guardrails.security import check_no_autonomous_opinion
from guardrails.validation import validate_inconsistency_citations
from schemas.inconsistency import Inconsistency
from schemas.review_notes import ReviewNotes
from services.document_service import document_service
from services.gemini_service import gemini_service

logger = logging.getLogger(__name__)


def identify_inconsistencies_node(state: AuditReviewState) -> dict[str, Any]:
    """Aggregate, validate, and deduplicate inconsistencies from parallel agents."""
    comp_findings = (state.get("completeness_results") or {}).get("findings", [])
    std_findings = (state.get("standards_results") or {}).get("findings", [])
    cmp_findings = (state.get("comparison_results") or {}).get("findings", [])
    wp = state.get("workpaper") or {}

    raw_findings = [*comp_findings, *std_findings, *cmp_findings]

    # Add prompt-injection alert if any untrusted instruction was neutralized on upload
    injection_flags = (wp.get("metadata") or {}).get("injection_flags") or []
    if injection_flags:
        raw_findings.append(
            {
                "issue_id": f"sec_{uuid.uuid4().hex[:8]}",
                "issue_type": "prompt_injection_alert",
                "description": (
                    "Suspicious instruction-like text was detected and neutralized during document ingestion: "
                    f"{', '.join(injection_flags)}."
                ),
                "severity": "high",
                "workpaper_reference": "Document Ingestion Security Scan",
                "standard_reference": "Enterprise AI Security Policy / Untrusted Input Guardrail",
                "evidence": f"Matched security rules: {', '.join(injection_flags)}",
                "suggested_question": "Confirm with the preparer why instruction-like text appeared in the uploaded workpaper.",
            }
        )

    parsed_models: list[Inconsistency] = []
    for item in raw_findings:
        try:
            model = Inconsistency.model_validate(item)
            parsed_models.append(model)
        except Exception as exc:
            logger.warning("Dropped invalid inconsistency item (%s): %s", exc, item)

    validated = validate_inconsistency_citations(
        parsed_models,
        standards_available=state.get("standards_available", False),
    )

    incomplete_evidence = (
        not state.get("standards_available", False)
        and not (state.get("comparison_results") or {}).get("prior_year_available", False)
    )

    for inc in validated:
        audit_logger.log_event(
            event_type="finding_flagged",
            client_id=state["client_id"],
            actor="review_agent",
            document_id=state["workpaper_id"],
            status=inc.severity,
            details={
                "issue_id": inc.issue_id,
                "issue_type": inc.issue_type,
                "workpaper_reference": inc.workpaper_reference,
                "standard_reference": inc.standard_reference,
            },
        )

    return {
        "inconsistencies": [v.model_dump() for v in validated],
        "incomplete_evidence": incomplete_evidence,
        "execution_log": [
            f"Identified and validated {len(validated)} inconsistencies (incomplete_evidence={incomplete_evidence})."
        ],
    }


def draft_review_notes_node(state: AuditReviewState) -> dict[str, Any]:
    """Draft structured ReviewNotes requiring senior reviewer approval."""
    wp = state.get("workpaper") or {}
    comp = state.get("completeness_results") or {}
    std = state.get("standards_results") or {}
    cmp_res = state.get("comparison_results") or {}
    inconsistencies_raw = state.get("inconsistencies") or []

    inconsistencies = [Inconsistency.model_validate(i) for i in inconsistencies_raw]
    missing_info = list(comp.get("missing_elements") or [])
    std_refs = list(std.get("cited_standards") or [])
    if not std_refs:
        std_refs = ["Insufficient Evidence - No applicable standards retrieved"]

    questions = []
    for inc in inconsistencies:
        if inc.suggested_question not in questions:
            questions.append(inc.suggested_question)

    mode = "Gemini AI" if gemini_service.is_available else "Deterministic Rule Engine"
    summary_parts = [
        f"Preliminary AI-assisted review of '{wp.get('filename', state['workpaper_id'])}' "
        f"({state.get('reporting_period', wp.get('reporting_period', ''))}) executed via {mode}.",
        comp.get("summary", ""),
        std.get("summary", ""),
        cmp_res.get("summary", ""),
        f"Total flagged items: {len(inconsistencies)}. "
        "Note: These review notes are advisory only and require Senior Reviewer approval before finalization.",
    ]
    summary = " ".join(p for p in summary_parts if p).strip()
    if not check_no_autonomous_opinion(summary):
        summary = (
            "Preliminary AI-assisted review completed. "
            "Senior Reviewer evaluation and approval are required."
        )

    notes = ReviewNotes(
        review_id=f"rev_{uuid.uuid4().hex[:10]}",
        workpaper_id=state["workpaper_id"],
        client_id=state["client_id"],
        reporting_period=state.get("reporting_period")
        or wp.get("reporting_period", "FY2025"),
        summary=summary,
        missing_information=missing_info,
        inconsistencies=inconsistencies,
        standard_references=std_refs,
        suggested_questions=questions,
        reviewer_status="pending_approval",
    )

    return {
        "review_notes": notes.model_dump(mode="json"),
        "analysis_mode": mode,
        "execution_log": [f"Drafted ReviewNotes '{notes.review_id}' (status=pending_approval)."],
    }


def senior_reviewer_approval_node(state: AuditReviewState) -> dict[str, Any]:
    """Persist drafted review notes and pause at Senior Reviewer Approval gate."""
    notes_dict = state.get("review_notes")
    if not notes_dict:
        return {
            "workflow_status": "failed",
            "errors": ["No review notes generated to submit for senior reviewer approval."],
        }

    notes = ReviewNotes.model_validate(notes_dict)
    document_service.save_review_notes(notes)

    audit_logger.log_event(
        event_type="review_completed",
        client_id=state["client_id"],
        actor=state.get("actor", "ai_workflow"),
        document_id=state["workpaper_id"],
        status="awaiting_senior_approval",
        details={
            "review_id": notes.review_id,
            "inconsistency_count": len(notes.inconsistencies),
            "analysis_mode": state.get("analysis_mode", "unknown"),
        },
    )

    return {
        "workflow_status": "awaiting_senior_approval",
        "execution_log": [
            f"Submitted ReviewNotes '{notes.review_id}' to Senior Reviewer Approval queue."
        ],
    }
