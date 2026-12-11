"""Integration tests for MCP tools and the LangGraph multi-agent workflow."""

from __future__ import annotations

import uuid

from agents.graph import run_workpaper_review
from mcp_server import tools as mcp_tools
from services.document_service import document_service
from tests.sample_dataset import EVALUATION_CASES, SYNTHETIC_STANDARDS, build_pdf_bytes


def test_langgraph_failed_document_routing() -> None:
    result = run_workpaper_review(
        workpaper_id="wp_nonexistent_999",
        client_id="client_test_missing",
        reporting_period="FY2025",
    )
    assert result["failed_document_processing"] is True
    assert result["workflow_status"] == "failed"


def test_end_to_end_workpaper_review_and_senior_approval() -> None:
    test_client = f"client_test_{uuid.uuid4().hex[:6]}"

    # Ensure ASC 606 standard is indexed
    std = SYNTHETIC_STANDARDS[0]
    document_service.ingest_standard(
        file_bytes=std["content"].encode("utf-8"),
        filename=std["filename"],
        framework=std["framework"],
        standard_code=std["standard_code"],
        title=std["title"],
    )

    case = EVALUATION_CASES[0]  # Revenue recognition case
    curr_pdf = build_pdf_bytes(case["current_filename"], case["current_sections"])
    prior_pdf = build_pdf_bytes(case["prior_filename"], case["prior_sections"])

    prior_wp = document_service.ingest_workpaper(
        file_bytes=prior_pdf,
        filename=case["prior_filename"],
        client_id=test_client,
        document_type=case["document_type"],
        reporting_period=case["prior_period"],
        year_type="previous",
    )
    assert prior_wp.processing_status == "processed"

    curr_wp = document_service.ingest_workpaper(
        file_bytes=curr_pdf,
        filename=case["current_filename"],
        client_id=test_client,
        document_type=case["document_type"],
        reporting_period=case["current_period"],
        year_type="current",
    )
    assert curr_wp.processing_status == "processed"

    # Verify MCP tools
    search_hits = mcp_tools.search_uploaded_workpapers(
        query="bill-and-hold", client_id=test_client, top_k=3
    )
    assert len(search_hits) >= 1

    # Run LangGraph workflow
    result = run_workpaper_review(
        workpaper_id=curr_wp.document_id,
        client_id=test_client,
        reporting_period="FY2025",
        actor="pytest_auditor",
    )
    assert result["workflow_status"] == "awaiting_senior_approval"
    assert len(result["inconsistencies"]) >= 2
    review_notes = result["review_notes"]
    assert review_notes is not None
    assert review_notes["reviewer_status"] == "pending_approval"

    # Senior reviewer approval
    updated = document_service.update_reviewer_decision(
        review_id=review_notes["review_id"],
        client_id=test_client,
        decision="approved",
        reviewer_name="Senior Partner Test",
        comments="Verified bill-and-hold exception.",
    )
    assert updated.reviewer_status == "approved"
