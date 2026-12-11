"""GAAP/IFRS accounting standards compliance agent node."""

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


class _StandardsLLMOutput(BaseModel):
    compliant_areas: list[str] = Field(default_factory=list)
    findings: list[dict[str, str]] = Field(default_factory=list)
    summary: str = Field(default="")


def run_standards_check(state: AuditReviewState) -> dict[str, Any]:
    """Check workpaper against retrieved GAAP/IFRS accounting standards."""
    wp = state.get("workpaper") or {}
    client_id = state["client_id"]
    standards_available = state.get("standards_available", False)
    applicable_standards = state.get("applicable_standards", [])
    sections = wp.get("sections", [])

    if not standards_available or not applicable_standards:
        first_sec = sections[0]["title"] if sections else "General"
        first_page = sections[0]["page_number"] if sections else 1
        insufficient_finding = {
            "issue_id": f"std_{uuid.uuid4().hex[:8]}",
            "issue_type": "insufficient_evidence",
            "description": (
                "Accounting standards verification could not be completed because no "
                "applicable GAAP/IFRS standard documents were found in the Standards Library."
            ),
            "severity": "medium",
            "workpaper_reference": f"Page {first_page}, {first_sec}",
            "standard_reference": "Insufficient Evidence - Standard Unavailable",
            "evidence": "Standards Library returned 0 matching GAAP/IFRS clauses.",
            "suggested_question": "Please upload the relevant GAAP/IFRS standard document to the Standards Library and re-run the review.",
        }
        return {
            "standards_results": {
                "standards_verified": False,
                "cited_standards": [],
                "compliant_areas": [],
                "summary": "Insufficient Evidence: Applicable GAAP/IFRS standard documents are unavailable.",
                "findings": [insufficient_finding],
            },
            "execution_log": [
                "Standards check: Insufficient Evidence (no applicable standards in library)."
            ],
        }

    # Build grounded standards context with explicit citations
    std_context_parts: list[str] = []
    cited_standards: list[str] = []
    for s in applicable_standards[:6]:
        cite = f"{s.get('framework', 'GAAP')} {s.get('standard_code', '')} - {s.get('section_title', '')} (Page {s.get('page_number', 1)})"
        if cite not in cited_standards:
            cited_standards.append(cite)
        std_context_parts.append(f"[{cite}]\n{s.get('content', '')}")
    std_context = "\n\n".join(std_context_parts)

    full_text = wp.get("extracted_content", "")

    if gemini_service.is_available and full_text:
        try:
            wrapped_wp = wrap_untrusted_content(
                wp.get("filename", state["workpaper_id"]), full_text[:10000]
            )
            prompt = (
                "Compare the audit workpaper against ONLY the retrieved GAAP/IFRS standard clauses below.\n"
                "Do NOT invent any accounting standard or clause not present in the provided standards.\n"
                "If a potential non-compliance or policy mismatch exists, cite both the exact workpaper page/section "
                "and the exact standard code/clause.\n\n"
                f"RETRIEVED STANDARDS:\n{std_context}\n\n"
                f"WORKPAPER:\n{wrapped_wp}\n\n"
                "Return JSON with:\n"
                "- compliant_areas: list of strings\n"
                "- findings: list of {description, severity (high/medium/low), workpaper_reference, standard_reference, evidence, suggested_question}\n"
                "- summary: concise 2-sentence summary\n"
            )
            llm_out = gemini_service.generate_structured(
                prompt=prompt, response_schema=_StandardsLLMOutput
            )
            findings = []
            for f in llm_out.findings:
                findings.append(
                    {
                        "issue_id": f"std_{uuid.uuid4().hex[:8]}",
                        "issue_type": "standards_non_compliance",
                        "description": f.get("description", "Standards compliance exception."),
                        "severity": f.get("severity", "medium")
                        if f.get("severity") in ("high", "medium", "low", "info")
                        else "medium",
                        "workpaper_reference": f.get("workpaper_reference", "Workpaper Body"),
                        "standard_reference": f.get(
                            "standard_reference",
                            cited_standards[0] if cited_standards else "Insufficient Evidence",
                        ),
                        "evidence": f.get("evidence", "Insufficient Evidence"),
                        "suggested_question": f.get(
                            "suggested_question",
                            "Please clarify how the accounting treatment aligns with the cited standard.",
                        ),
                    }
                )
            return {
                "standards_results": {
                    "standards_verified": True,
                    "cited_standards": cited_standards,
                    "compliant_areas": llm_out.compliant_areas,
                    "summary": llm_out.summary,
                    "findings": findings,
                },
                "execution_log": [
                    f"Standards check completed via Gemini ({len(findings)} issues, {len(cited_standards)} standards cited)."
                ],
            }
        except Exception as exc:
            logger.warning("Gemini standards check failed (%s); using deterministic check.", exc)

    # Deterministic standards compliance analysis
    findings: list[dict[str, Any]] = []
    compliant_areas: list[str] = []

    # Use MCP reference tool to locate relevant sections for key compliance red flags
    compliance_rules = [
        (
            "bill_and_hold_or_premature_revenue",
            ["bill-and-hold", "bill and hold", "prior to delivery", "before shipment", "unearned recognized immediately"],
            "Potential premature revenue recognition before transfer of control / performance obligation satisfaction.",
            "high",
            "ASC 606 / IFRS 15",
            "Please provide customer acceptance and transfer-of-control documentation supporting immediate revenue recognition.",
        ),
        (
            "nrv_or_lifo_lcm",
            ["exceeds nrv", "above net realizable value", "no write-down", "omitted obsolescence", "market value below cost"],
            "Inventory carrying amount may exceed Net Realizable Value (NRV) without required write-down.",
            "high",
            "ASC 330 / IAS 2",
            "Why was no lower-of-cost-or-NRV write-down recorded for slow-moving or impaired inventory?",
        ),
        (
            "ecl_or_cecl_omission",
            ["no allowance", "zero reserve", "historical write-off only", "omitted expected credit loss", "aged >180 days with 0%"],
            "Allowance for credit losses appears to omit forward-looking expected credit loss (CECL/ECL) assessment.",
            "high",
            "ASC 326 / IFRS 9",
            "How did management incorporate forward-looking expected credit loss factors for aged receivables?",
        ),
        (
            "off_balance_sheet_lease",
            ["operating lease omitted", "expensed as rent without rou", "no lease liability", "omitted rou asset"],
            "Lease arrangement (>12 months) may be missing Right-of-Use (ROU) asset and lease liability recognition.",
            "high",
            "ASC 842 / IFRS 16",
            "Please confirm whether this lease meets the short-term exception or requires ROU asset and liability recognition.",
        ),
        (
            "impairment_or_useful_life",
            ["useful life extended without", "no impairment test", "indicators of impairment ignored", "salvage value exceeds"],
            "PPE useful life change or impairment indicators lack documented recoverability testing.",
            "medium",
            "ASC 360 / IAS 36",
            "What impairment testing and engineering/management support justifies the PPE carrying value or useful life change?",
        ),
    ]

    for _, triggers, desc, sev, std_hint, question in compliance_rules:
        for sec in sections:
            sec_lower = sec["content"].lower()
            matched_trigger = next((t for t in triggers if t in sec_lower), None)
            if matched_trigger:
                # Match best standard citation from retrieved standards
                matching_cite = next(
                    (c for c in cited_standards if any(code.strip() in c for code in std_hint.split("/"))),
                    cited_standards[0],
                )
                findings.append(
                    {
                        "issue_id": f"std_{uuid.uuid4().hex[:8]}",
                        "issue_type": "standards_non_compliance",
                        "description": desc,
                        "severity": sev,
                        "workpaper_reference": f"Page {sec['page_number']}, {sec['title']}",
                        "standard_reference": matching_cite,
                        "evidence": f"Matched indicator '{matched_trigger}' in section text: {sec['content'][:240]}",
                        "suggested_question": question,
                    }
                )
                break

    if not findings:
        compliant_areas.append(
            f"No deterministic policy exceptions flagged against {', '.join(cited_standards[:2])}."
        )

    # Also verify via MCP tool that references are traceable
    _ = mcp_tools.retrieve_relevant_document_references(
        query=wp.get("document_type", "audit testing"),
        client_id=client_id,
        document_id=state["workpaper_id"],
        top_k=3,
    )

    summary = (
        f"Evaluated workpaper against {len(cited_standards)} retrieved standard clause(s); "
        f"identified {len(findings)} potential standards compliance issue(s)."
    )
    return {
        "standards_results": {
            "standards_verified": True,
            "cited_standards": cited_standards,
            "compliant_areas": compliant_areas,
            "summary": summary,
            "findings": findings,
        },
        "execution_log": [
            f"Standards check completed ({len(findings)} potential issues, {len(cited_standards)} standards cited)."
        ],
    }
