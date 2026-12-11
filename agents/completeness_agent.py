"""Completeness checking agent node."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from pydantic import BaseModel, Field

from agents.state import AuditReviewState
from guardrails.security import wrap_untrusted_content
from mcp_server import tools as mcp_tools
from services.gemini_service import gemini_service

logger = logging.getLogger(__name__)

REQUIRED_WORKPAPER_ELEMENTS = [
    ("Objective", ["objective", "purpose", "audit objective"]),
    ("Scope & Period", ["scope", "period", "materiality", "cutoff"]),
    ("Population & Sampling", ["population", "sample", "sampling", "selection"]),
    ("Testing Procedures", ["procedure", "testing", "test of", "recalculation", "vouching", "inspection"]),
    ("Evidence & Tie-Out", ["tie-out", "tie out", "reconcil", "gl ", "general ledger", "trial balance", "invoice", "contract"]),
    ("Conclusion & Sign-Off", ["conclusion", "prepared by", "reviewed by", "sign-off", "sign off"]),
]


class _CompletenessLLMOutput(BaseModel):
    missing_elements: list[str] = Field(default_factory=list)
    present_elements: list[str] = Field(default_factory=list)
    findings: list[dict[str, str]] = Field(default_factory=list)
    summary: str = Field(default="")


def run_completeness_check(state: AuditReviewState) -> dict[str, Any]:
    """Cross-check workpaper completeness against standard audit documentation elements."""
    wp = state.get("workpaper") or {}
    client_id = state["client_id"]
    doc_id = state["workpaper_id"]

    # Use MCP tool to retrieve structured sections
    sec_payload = mcp_tools.retrieve_workpaper_sections(
        document_id=doc_id, client_id=client_id
    )
    sections = sec_payload.get("sections", [])
    full_text = wp.get("extracted_content", "")

    if gemini_service.is_available and full_text:
        try:
            wrapped = wrap_untrusted_content(
                wp.get("filename", doc_id), full_text[:12000]
            )
            prompt = (
                "Analyze the following audit workpaper for documentation completeness.\n"
                "Check whether these essential elements are present and adequately documented:\n"
                "1. Audit Objective\n2. Scope & Materiality\n3. Population & Sampling Methodology\n"
                "4. Testing Procedures\n5. Supporting Evidence & GL Tie-Out\n6. Preparer Conclusion & Reviewer Sign-Off\n\n"
                "Return JSON with:\n"
                "- present_elements: list of strings\n"
                "- missing_elements: list of strings\n"
                "- findings: list of {description, severity (high/medium/low), workpaper_reference, evidence, suggested_question}\n"
                "- summary: concise 2-sentence summary\n\n"
                f"{wrapped}"
            )
            llm_out = gemini_service.generate_structured(
                prompt=prompt, response_schema=_CompletenessLLMOutput
            )
            inconsistencies = []
            for f in llm_out.findings:
                inconsistencies.append(
                    {
                        "issue_id": f"comp_{uuid.uuid4().hex[:8]}",
                        "issue_type": "completeness_gap",
                        "description": f.get("description", "Documentation completeness gap."),
                        "severity": f.get("severity", "medium")
                        if f.get("severity") in ("high", "medium", "low", "info")
                        else "medium",
                        "workpaper_reference": f.get(
                            "workpaper_reference", "General Workpaper Structure"
                        ),
                        "standard_reference": "PCAOB AS 1215 / ISA 230 Audit Documentation",
                        "evidence": f.get("evidence", "Element not documented in workpaper."),
                        "suggested_question": f.get(
                            "suggested_question",
                            "Please provide the missing audit documentation element and supporting tie-out.",
                        ),
                    }
                )
            return {
                "completeness_results": {
                    "present_elements": llm_out.present_elements,
                    "missing_elements": llm_out.missing_elements,
                    "summary": llm_out.summary,
                    "findings": inconsistencies,
                },
                "execution_log": [
                    f"Completeness check completed via Gemini ({len(inconsistencies)} gaps found)."
                ],
            }
        except Exception as exc:
            logger.warning("Gemini completeness check failed (%s); using deterministic check.", exc)

    # Deterministic completeness check
    lowered = full_text.lower()
    present: list[str] = []
    missing: list[str] = []
    findings: list[dict[str, Any]] = []

    for label, keywords in REQUIRED_WORKPAPER_ELEMENTS:
        if any(kw in lowered for kw in keywords):
            present.append(label)
        else:
            missing.append(label)
            first_sec = sections[0]["title"] if sections else "Document Structure"
            first_page = sections[0]["page_number"] if sections else 1
            findings.append(
                {
                    "issue_id": f"comp_{uuid.uuid4().hex[:8]}",
                    "issue_type": "completeness_gap",
                    "description": f"Missing or undocumented required workpaper section: '{label}'.",
                    "severity": "high" if label in ("Testing Procedures", "Evidence & Tie-Out", "Conclusion & Sign-Off") else "medium",
                    "workpaper_reference": f"Page {first_page}, {first_sec} (Overall Workpaper)",
                    "standard_reference": "Audit Documentation Completeness (ISA 230 / AS 1215)",
                    "evidence": f"No references to {', '.join(keywords[:3])} found in extracted workpaper text.",
                    "suggested_question": f"Can the engagement team document the '{label}' section and attach supporting evidence?",
                }
            )

    # Check for explicit TBD / placeholder markers
    for sec in sections:
        sec_lower = sec["content"].lower()
        if any(marker in sec_lower for marker in ("tbd", "pending", "to be completed", "[insert", "missing")):
            findings.append(
                {
                    "issue_id": f"comp_{uuid.uuid4().hex[:8]}",
                    "issue_type": "completeness_gap",
                    "description": f"Unresolved placeholder or pending item detected in '{sec['title']}'.",
                    "severity": "high",
                    "workpaper_reference": f"Page {sec['page_number']}, {sec['title']}",
                    "standard_reference": "Audit Documentation Completeness (ISA 230 / AS 1215)",
                    "evidence": sec["content"][:260],
                    "suggested_question": f"When will the pending/TBD item in '{sec['title']}' be resolved and signed off?",
                }
            )

    summary = (
        f"Checked {len(REQUIRED_WORKPAPER_ELEMENTS)} required documentation elements: "
        f"{len(present)} present, {len(missing)} missing."
    )
    return {
        "completeness_results": {
            "present_elements": present,
            "missing_elements": missing,
            "summary": summary,
            "findings": findings,
        },
        "execution_log": [
            f"Completeness check completed ({len(findings)} gaps identified)."
        ],
    }
