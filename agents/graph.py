"""LangGraph multi-agent workflow orchestrating audit workpaper review."""

from __future__ import annotations

import logging
from typing import Any

from langgraph.graph import END, START, StateGraph

from agents.comparison_agent import run_prior_year_comparison
from agents.completeness_agent import run_completeness_check
from agents.review_agent import (
    draft_review_notes_node,
    identify_inconsistencies_node,
    senior_reviewer_approval_node,
)
from agents.standards_agent import run_standards_check
from agents.state import AuditReviewState
from guardrails.audit_logger import audit_logger
from mcp_server import tools as mcp_tools
from services.document_service import document_service

logger = logging.getLogger(__name__)


def load_workpaper_node(state: AuditReviewState) -> dict[str, Any]:
    """Node 1: Load and validate target workpaper with tenant isolation."""
    workpaper_id = state["workpaper_id"]
    client_id = state["client_id"]
    actor = state.get("actor", "auditor")

    audit_logger.log_event(
        event_type="review_started",
        client_id=client_id,
        actor=actor,
        document_id=workpaper_id,
        status="started",
        details={"reporting_period": state.get("reporting_period", "")},
    )

    try:
        wp = document_service.get_workpaper(document_id=workpaper_id, client_id=client_id)
    except Exception as exc:
        return {
            "workpaper": None,
            "failed_document_processing": True,
            "workflow_status": "failed",
            "errors": [f"Document access/load failed: {exc}"],
            "execution_log": [f"Load Workpaper failed: {exc}"],
        }

    if not wp or wp.processing_status == "failed" or not wp.extracted_content.strip():
        return {
            "workpaper": wp.model_dump(mode="json") if wp else None,
            "failed_document_processing": True,
            "workflow_status": "failed",
            "errors": ["Workpaper not found or document extraction failed."],
            "execution_log": ["Load Workpaper failed: missing or unextracted document."],
        }

    return {
        "workpaper": wp.model_dump(mode="json"),
        "reporting_period": state.get("reporting_period") or wp.reporting_period,
        "failed_document_processing": False,
        "execution_log": [f"Loaded workpaper '{wp.filename}' ({len(wp.sections)} sections)."],
    }


def load_standards_node(state: AuditReviewState) -> dict[str, Any]:
    """Node 2: Retrieve applicable GAAP/IFRS accounting standards via MCP tools."""
    wp = state.get("workpaper") or {}
    query = f"{wp.get('document_type', '')} {wp.get('filename', '')} {wp.get('extracted_content', '')[:500]}"
    hits = mcp_tools.search_gaap_ifrs_standards(
        query=query,
        top_k=6,
        client_id=state["client_id"],
    )
    standards_available = len(hits) > 0
    return {
        "applicable_standards": hits,
        "standards_available": standards_available,
        "missing_standards": not standards_available,
        "execution_log": [
            f"Loaded {len(hits)} applicable standard clause(s) (standards_available={standards_available})."
        ],
    }


def handle_error_node(state: AuditReviewState) -> dict[str, Any]:
    """Terminal error handler when document processing fails."""
    errors = state.get("errors") or ["Unknown document processing failure."]
    audit_logger.log_event(
        event_type="review_completed",
        client_id=state["client_id"],
        actor=state.get("actor", "ai_workflow"),
        document_id=state["workpaper_id"],
        status="failed",
        details={"errors": errors},
    )
    return {
        "workflow_status": "failed",
        "execution_log": ["Workflow terminated early due to failed document processing."],
    }


def route_after_load(state: AuditReviewState) -> str:
    """Conditional routing after Load Workpaper."""
    if state.get("failed_document_processing"):
        return "handle_error"
    return "load_applicable_standards"


def build_audit_review_graph():
    """Construct and compile the LangGraph audit workpaper review StateGraph."""
    builder = StateGraph(AuditReviewState)

    builder.add_node("load_workpaper", load_workpaper_node)
    builder.add_node("handle_error", handle_error_node)
    builder.add_node("load_applicable_standards", load_standards_node)

    # Parallel evaluation nodes
    builder.add_node("cross_check_completeness", run_completeness_check)
    builder.add_node("check_standards_compliance", run_standards_check)
    builder.add_node("compare_previous_year", run_prior_year_comparison)

    # Synthesis & approval gate
    builder.add_node("identify_inconsistencies", identify_inconsistencies_node)
    builder.add_node("draft_review_notes", draft_review_notes_node)
    builder.add_node("senior_reviewer_approval", senior_reviewer_approval_node)

    # Edges
    builder.add_edge(START, "load_workpaper")
    builder.add_conditional_edges(
        "load_workpaper",
        route_after_load,
        {
            "handle_error": "handle_error",
            "load_applicable_standards": "load_applicable_standards",
        },
    )
    builder.add_edge("handle_error", END)

    # Fan-out to 3 parallel checks
    builder.add_edge("load_applicable_standards", "cross_check_completeness")
    builder.add_edge("load_applicable_standards", "check_standards_compliance")
    builder.add_edge("load_applicable_standards", "compare_previous_year")

    # Fan-in to inconsistency synthesis
    builder.add_edge("cross_check_completeness", "identify_inconsistencies")
    builder.add_edge("check_standards_compliance", "identify_inconsistencies")
    builder.add_edge("compare_previous_year", "identify_inconsistencies")

    builder.add_edge("identify_inconsistencies", "draft_review_notes")
    builder.add_edge("draft_review_notes", "senior_reviewer_approval")
    builder.add_edge("senior_reviewer_approval", END)

    return builder.compile()


audit_review_graph = build_audit_review_graph()


def run_workpaper_review(
    workpaper_id: str,
    client_id: str,
    reporting_period: str = "",
    actor: str = "auditor",
) -> AuditReviewState:
    """Execute the full LangGraph audit workpaper review workflow."""
    initial_state: AuditReviewState = {
        "workpaper_id": workpaper_id,
        "client_id": client_id,
        "reporting_period": reporting_period,
        "actor": actor,
        "execution_log": [],
        "errors": [],
    }
    return audit_review_graph.invoke(initial_state)
