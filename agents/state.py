"""Shared LangGraph workflow state for the AI Audit Workpaper Review Agent."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class AuditReviewState(TypedDict, total=False):
    """State passed across all LangGraph nodes."""

    # Inputs
    workpaper_id: str
    client_id: str
    reporting_period: str
    actor: str

    # Loaded Artifacts
    workpaper: dict[str, Any] | None
    prior_workpapers: list[dict[str, Any]]
    applicable_standards: list[dict[str, Any]]
    standards_available: bool

    # Parallel Branch Outputs
    completeness_results: dict[str, Any]
    standards_results: dict[str, Any]
    comparison_results: dict[str, Any]

    # Synthesized Outputs
    inconsistencies: list[dict[str, Any]]
    review_notes: dict[str, Any] | None

    # Control & Routing Flags
    failed_document_processing: bool
    missing_standards: bool
    incomplete_evidence: bool
    workflow_status: str
    analysis_mode: str

    # Append-only logs & errors across parallel nodes
    execution_log: Annotated[list[str], operator.add]
    errors: Annotated[list[str], operator.add]
