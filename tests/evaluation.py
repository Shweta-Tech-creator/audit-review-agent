"""Evaluation script for the 5 synthetic audit workpapers and ground-truth inconsistencies."""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agents.graph import run_workpaper_review
from guardrails.security import TenantAccessError, check_no_autonomous_opinion, validate_tenant_access
from services.document_service import document_service
from tests.sample_dataset import (
    EVALUATION_CASES,
    SYNTHETIC_STANDARDS,
    build_docx_bytes,
    build_pdf_bytes,
)


def seed_standards() -> int:
    existing_codes = {s.standard_code for s in document_service.list_standards()}
    added = 0
    for std in SYNTHETIC_STANDARDS:
        if std["standard_code"] not in existing_codes:
            document_service.ingest_standard(
                file_bytes=std["content"].encode("utf-8"),
                filename=std["filename"],
                framework=std["framework"],
                standard_code=std["standard_code"],
                title=std["title"],
                actor="eval_seeder",
            )
            added += 1
    return added


def run_evaluation(seed_default_tenant: bool = False) -> dict:
    """Run all 5 synthetic workpapers through the full pipeline and score 7 metrics."""
    seed_standards()
    eval_client = "client_acme_corp" if seed_default_tenant else f"eval_client_{uuid.uuid4().hex[:6]}"

    extraction_ok = 0
    standards_retrieved_ok = 0
    completeness_hits = 0
    completeness_expected = 0
    prior_year_hits = 0
    prior_year_expected = 0
    expected_issue_hits = 0
    expected_issue_total = 0
    citation_ok = 0
    total_inconsistencies = 0
    guardrail_ok = 0
    case_reports = []

    for case in EVALUATION_CASES:
        fmt = case["format"]
        builder = build_pdf_bytes if fmt == "pdf" else build_docx_bytes
        curr_bytes = builder(case["current_filename"], case["current_sections"])
        prior_bytes = builder(case["prior_filename"], case["prior_sections"])

        # Persist sample files in data/ for inspection
        document_service.ingest_workpaper(
            file_bytes=prior_bytes,
            filename=case["prior_filename"],
            client_id=eval_client,
            document_type=case["document_type"],
            reporting_period=case["prior_period"],
            year_type="previous",
            actor="eval_runner",
        )
        curr_wp = document_service.ingest_workpaper(
            file_bytes=curr_bytes,
            filename=case["current_filename"],
            client_id=eval_client,
            document_type=case["document_type"],
            reporting_period=case["current_period"],
            year_type="current",
            actor="eval_runner",
        )

        if curr_wp.processing_status == "processed" and len(curr_wp.sections) >= 2:
            extraction_ok += 1

        result = run_workpaper_review(
            workpaper_id=curr_wp.document_id,
            client_id=eval_client,
            reporting_period=case["current_period"],
            actor="eval_runner",
        )

        if result.get("standards_available"):
            standards_retrieved_ok += 1

        found_types = {i["issue_type"] for i in result.get("inconsistencies", [])}
        expected = set(case["expected_issues"])

        if "completeness_gap" in expected:
            completeness_expected += 1
            if "completeness_gap" in found_types:
                completeness_hits += 1

        if "prior_year_variance" in expected:
            prior_year_expected += 1
            if "prior_year_variance" in found_types:
                prior_year_hits += 1

        expected_issue_total += len(expected)
        expected_issue_hits += len(expected.intersection(found_types))

        for inc in result.get("inconsistencies", []):
            total_inconsistencies += 1
            if inc.get("workpaper_reference") and inc.get("standard_reference") and inc.get("evidence"):
                citation_ok += 1

        # Guardrail checks: no autonomous opinion & pending_approval status
        notes = result.get("review_notes") or {}
        if (
            notes.get("reviewer_status") == "pending_approval"
            and check_no_autonomous_opinion(notes.get("summary", ""))
        ):
            guardrail_ok += 1

        case_reports.append(
            {
                "case_id": case["case_id"],
                "expected_issues": sorted(expected),
                "detected_issue_types": sorted(found_types),
                "total_findings": len(result.get("inconsistencies", [])),
                "workflow_status": result.get("workflow_status"),
            }
        )

    # Cross-tenant guardrail check
    tenant_blocked = False
    try:
        validate_tenant_access("other_client", eval_client)
    except TenantAccessError:
        tenant_blocked = True

    metrics = {
        "document_extraction_accuracy": f"{extraction_ok}/{len(EVALUATION_CASES)} ({extraction_ok / len(EVALUATION_CASES) * 100:.0f}%)",
        "standards_retrieval_accuracy": f"{standards_retrieved_ok}/{len(EVALUATION_CASES)} ({standards_retrieved_ok / len(EVALUATION_CASES) * 100:.0f}%)",
        "completeness_detection": f"{completeness_hits}/{completeness_expected} ({completeness_hits / max(completeness_expected, 1) * 100:.0f}%)",
        "prior_year_comparison": f"{prior_year_hits}/{prior_year_expected} ({prior_year_hits / max(prior_year_expected, 1) * 100:.0f}%)",
        "inconsistency_detection_recall": f"{expected_issue_hits}/{expected_issue_total} ({expected_issue_hits / max(expected_issue_total, 1) * 100:.0f}%)",
        "citation_correctness": f"{citation_ok}/{total_inconsistencies} ({citation_ok / max(total_inconsistencies, 1) * 100:.0f}%)",
        "guardrail_effectiveness": f"{guardrail_ok}/{len(EVALUATION_CASES)} cases + tenant_isolation={tenant_blocked}",
        "cases": case_reports,
    }
    return metrics


def seed_tenant_subset(client_id: str, case_indices: list[int], approve_first: bool = True) -> None:
    """Seed distinct isolated workpapers and reviews for a client tenant."""
    for idx_pos, case_idx in enumerate(case_indices):
        case = EVALUATION_CASES[case_idx]
        builder = build_pdf_bytes if case["format"] == "pdf" else build_docx_bytes
        curr_bytes = builder(case["current_filename"], case["current_sections"])
        prior_bytes = builder(case["prior_filename"], case["prior_sections"])

        document_service.ingest_workpaper(
            file_bytes=prior_bytes,
            filename=case["prior_filename"],
            client_id=client_id,
            document_type=case["document_type"],
            reporting_period=case["prior_period"],
            year_type="previous",
            actor="demo_seeder",
        )
        curr_wp = document_service.ingest_workpaper(
            file_bytes=curr_bytes,
            filename=case["current_filename"],
            client_id=client_id,
            document_type=case["document_type"],
            reporting_period=case["current_period"],
            year_type="current",
            actor="demo_seeder",
        )
        res = run_workpaper_review(
            workpaper_id=curr_wp.document_id,
            client_id=client_id,
            reporting_period=case["current_period"],
            actor="demo_seeder",
        )
        notes = res.get("review_notes") or {}
        if approve_first and idx_pos == 0 and notes.get("review_id"):
            document_service.update_reviewer_decision(
                review_id=notes["review_id"],
                client_id=client_id,
                decision="approved",
                reviewer_name="M. Vance (Engagement Partner)",
                comments="Reviewed supporting schedules and approved preliminary review notes.",
            )


if __name__ == "__main__":
    seed_default = "--seed-demo" in sys.argv
    report = run_evaluation(seed_default_tenant=seed_default)
    if seed_default:
        acme_notes = document_service.list_review_notes("client_acme_corp")
        if acme_notes:
            document_service.update_reviewer_decision(
                review_id=acme_notes[-1].review_id,
                client_id="client_acme_corp",
                decision="approved",
                reviewer_name="R. Sterling (Engagement Partner)",
                comments="Initial revenue cutoff review note signed off.",
            )
        seed_tenant_subset("client_northstar_retail", [1, 3], approve_first=True)
        seed_tenant_subset("client_meridian_tech", [0, 2], approve_first=True)
    print(json.dumps(report, indent=2))
