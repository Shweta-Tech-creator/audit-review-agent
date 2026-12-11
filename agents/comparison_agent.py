"""Previous-year workpaper comparison agent node."""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any

from pydantic import BaseModel, Field

from agents.state import AuditReviewState
from guardrails.security import wrap_untrusted_content
from mcp_server import tools as mcp_tools
from services.gemini_service import gemini_service

logger = logging.getLogger(__name__)

CURRENCY_RE = re.compile(r"\$\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]+)?|[0-9]+(?:\.[0-9]+)?)")


class _ComparisonLLMOutput(BaseModel):
    variances: list[str] = Field(default_factory=list)
    findings: list[dict[str, str]] = Field(default_factory=list)
    summary: str = Field(default="")


def _extract_primary_amount(text: str) -> float | None:
    matches = CURRENCY_RE.findall(text or "")
    if not matches:
        return None
    try:
        vals = [float(m.replace(",", "")) for m in matches]
        return max(vals) if vals else None
    except ValueError:
        return None


def run_prior_year_comparison(state: AuditReviewState) -> dict[str, Any]:
    """Compare current-year workpaper against prior-year workpaper(s)."""
    wp = state.get("workpaper") or {}
    client_id = state["client_id"]
    doc_type = wp.get("document_type", "")
    sections = wp.get("sections", [])
    applicable_standards = state.get("applicable_standards", [])
    default_std_ref = (
        f"{applicable_standards[0].get('framework', 'GAAP')} {applicable_standards[0].get('standard_code', '')} (Consistency Principle)"
        if applicable_standards
        else "ISA 520 / AS 2305 Analytical Procedures (Consistency)"
    )

    prior_wps = mcp_tools.retrieve_prior_year_workpapers(
        client_id=client_id,
        document_type=doc_type,
    )
    if not prior_wps:
        # Try broader retrieval across all prior-year workpapers for this client
        prior_wps = mcp_tools.retrieve_prior_year_workpapers(client_id=client_id)

    if not prior_wps:
        first_sec = sections[0]["title"] if sections else "General"
        first_page = sections[0]["page_number"] if sections else 1
        return {
            "prior_workpapers": [],
            "comparison_results": {
                "prior_year_available": False,
                "variances": [],
                "summary": "Insufficient Evidence: No previous-year workpaper uploaded for comparison.",
                "findings": [
                    {
                        "issue_id": f"cmp_{uuid.uuid4().hex[:8]}",
                        "issue_type": "insufficient_evidence",
                        "description": "Prior-year comparison could not be performed because no previous-year workpaper was found for this client.",
                        "severity": "info",
                        "workpaper_reference": f"Page {first_page}, {first_sec}",
                        "standard_reference": default_std_ref,
                        "evidence": "0 previous-year workpapers found in client repository.",
                        "suggested_question": "Please upload the corresponding prior-year workpaper to enable year-over-year analytical comparison.",
                    }
                ],
            },
            "execution_log": ["Prior-year comparison skipped (no prior-year workpaper found)."],
        }

    prior_wp = prior_wps[0]
    curr_text = wp.get("extracted_content", "")
    prior_text = prior_wp.get("extracted_content", "")

    if gemini_service.is_available and curr_text and prior_text:
        try:
            wrapped_curr = wrap_untrusted_content(wp.get("filename", "current"), curr_text[:8000])
            wrapped_prior = wrap_untrusted_content(prior_wp.get("filename", "prior"), prior_text[:8000])
            prompt = (
                "Compare the current-year audit workpaper against the prior-year workpaper.\n"
                "Identify material balance variances (>15%), accounting policy/methodology changes, "
                "or unexplained shifts in assumptions.\n"
                "Cite exact page/section references from the current workpaper.\n\n"
                f"CURRENT YEAR:\n{wrapped_curr}\n\n"
                f"PRIOR YEAR:\n{wrapped_prior}\n\n"
                "Return JSON with:\n"
                "- variances: list of key YoY variance observations\n"
                "- findings: list of {description, severity (high/medium/low), workpaper_reference, evidence, suggested_question}\n"
                "- summary: concise 2-sentence summary\n"
            )
            llm_out = gemini_service.generate_structured(
                prompt=prompt, response_schema=_ComparisonLLMOutput
            )
            findings = []
            for f in llm_out.findings:
                findings.append(
                    {
                        "issue_id": f"cmp_{uuid.uuid4().hex[:8]}",
                        "issue_type": "prior_year_variance",
                        "description": f.get("description", "Prior-year variance detected."),
                        "severity": f.get("severity", "medium")
                        if f.get("severity") in ("high", "medium", "low", "info")
                        else "medium",
                        "workpaper_reference": f.get("workpaper_reference", "Current Year Workpaper"),
                        "standard_reference": default_std_ref,
                        "evidence": f.get("evidence", "Insufficient Evidence"),
                        "suggested_question": f.get(
                            "suggested_question",
                            "Please explain the business and accounting drivers for this year-over-year change.",
                        ),
                    }
                )
            return {
                "prior_workpapers": prior_wps,
                "comparison_results": {
                    "prior_year_available": True,
                    "prior_filename": prior_wp.get("filename"),
                    "variances": llm_out.variances,
                    "summary": llm_out.summary,
                    "findings": findings,
                },
                "execution_log": [
                    f"Prior-year comparison completed via Gemini against '{prior_wp.get('filename')}' ({len(findings)} variances)."
                ],
            }
        except Exception as exc:
            logger.warning("Gemini comparison failed (%s); using deterministic comparison.", exc)

    # Deterministic YoY analytical comparison
    findings: list[dict[str, Any]] = []
    variances: list[str] = []

    curr_amt = _extract_primary_amount(curr_text)
    prior_amt = _extract_primary_amount(prior_text)
    first_sec = sections[0]["title"] if sections else "Summary"
    first_page = sections[0]["page_number"] if sections else 1

    if curr_amt is not None and prior_amt is not None and prior_amt > 0:
        pct_change = ((curr_amt - prior_amt) / prior_amt) * 100.0
        variances.append(
            f"Largest reported dollar figure changed from ${prior_amt:,.2f} ({prior_wp.get('reporting_period')}) "
            f"to ${curr_amt:,.2f} ({wp.get('reporting_period')}), a {pct_change:+.1f}% variance."
        )
        if abs(pct_change) >= 20.0:
            findings.append(
                {
                    "issue_id": f"cmp_{uuid.uuid4().hex[:8]}",
                    "issue_type": "prior_year_variance",
                    "description": (
                        f"Material year-over-year variance of {pct_change:+.1f}% detected "
                        f"(${prior_amt:,.2f} in prior year vs. ${curr_amt:,.2f} in current year)."
                    ),
                    "severity": "high" if abs(pct_change) >= 35.0 else "medium",
                    "workpaper_reference": f"Page {first_page}, {first_sec}",
                    "standard_reference": default_std_ref,
                    "evidence": (
                        f"Current workpaper ({wp.get('filename')}): ${curr_amt:,.2f}; "
                        f"Prior workpaper ({prior_wp.get('filename')}): ${prior_amt:,.2f}."
                    ),
                    "suggested_question": (
                        f"What operational or accounting factors drove the {pct_change:+.1f}% change "
                        "compared to the prior period, and was corroborating evidence obtained?"
                    ),
                }
            )

    # Check for methodology / policy change keywords
    policy_change_markers = [
        "changed from",
        "revised method",
        "change in accounting",
        "switched from",
        "updated assumption",
        "extended useful life",
        "reduced reserve",
    ]
    for sec in sections:
        sec_lower = sec["content"].lower()
        hit = next((m for m in policy_change_markers if m in sec_lower), None)
        if hit:
            variances.append(f"Policy/methodology shift noted in '{sec['title']}'.")
            findings.append(
                {
                    "issue_id": f"cmp_{uuid.uuid4().hex[:8]}",
                    "issue_type": "prior_year_variance",
                    "description": f"Accounting methodology or estimate change indicated ('{hit}') compared to prior year.",
                    "severity": "high",
                    "workpaper_reference": f"Page {sec['page_number']}, {sec['title']}",
                    "standard_reference": default_std_ref,
                    "evidence": sec["content"][:240],
                    "suggested_question": "Is this change in accounting estimate or policy properly disclosed and retrospectively/prospectively applied?",
                }
            )
            break

    summary = (
        f"Compared against prior-year workpaper '{prior_wp.get('filename')}' "
        f"({prior_wp.get('reporting_period')}); identified {len(findings)} notable variance(s)."
    )
    return {
        "prior_workpapers": prior_wps,
        "comparison_results": {
            "prior_year_available": True,
            "prior_filename": prior_wp.get("filename"),
            "variances": variances,
            "summary": summary,
            "findings": findings,
        },
        "execution_log": [
            f"Prior-year comparison completed against '{prior_wp.get('filename')}' ({len(findings)} findings)."
        ],
    }
