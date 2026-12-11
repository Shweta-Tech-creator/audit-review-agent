"""MCP tool implementations for workpaper search, standards lookup, and references."""

from __future__ import annotations

from typing import Any

from guardrails.audit_logger import audit_logger
from guardrails.security import validate_query_safety
from rag.retriever import retrieve_standard_chunks, retrieve_workpaper_chunks
from services.document_service import document_service


def search_uploaded_workpapers(
    query: str,
    client_id: str,
    reporting_period: str | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Search uploaded current-year and prior-year workpapers for a specific client."""
    validate_query_safety(query, active_client_id=client_id)
    results = retrieve_workpaper_chunks(
        query=query,
        client_id=client_id,
        reporting_period=reporting_period,
        top_k=top_k,
    )
    audit_logger.log_event(
        event_type="mcp_tool_call",
        client_id=client_id,
        actor="mcp_server",
        status="success",
        details={
            "tool": "search_uploaded_workpapers",
            "query": query[:150],
            "hits": len(results),
        },
    )
    return [
        {
            "document_id": r["document_id"],
            "filename": r["filename"],
            "page_number": r["page_number"],
            "section_title": r["section_title"],
            "reporting_period": r["reporting_period"],
            "year_type": r["year_type"],
            "score": r["score"],
            "content": r["content"],
        }
        for r in results
    ]


def retrieve_workpaper_sections(
    document_id: str,
    client_id: str,
    section_query: str | None = None,
) -> dict[str, Any]:
    """Retrieve structured sections of a specific workpaper with tenant isolation."""
    wp = document_service.get_workpaper(document_id=document_id, client_id=client_id)
    if not wp:
        return {"found": False, "document_id": document_id, "sections": []}

    sections = wp.sections
    if section_query:
        q = section_query.lower()
        sections = [
            s
            for s in sections
            if q in s.title.lower() or q in s.content.lower()
        ]

    audit_logger.log_event(
        event_type="mcp_tool_call",
        client_id=client_id,
        actor="mcp_server",
        document_id=document_id,
        status="success",
        details={
            "tool": "retrieve_workpaper_sections",
            "section_count": len(sections),
        },
    )
    return {
        "found": True,
        "document_id": wp.document_id,
        "filename": wp.filename,
        "document_type": wp.document_type,
        "reporting_period": wp.reporting_period,
        "year_type": wp.year_type,
        "sections": [s.model_dump() for s in sections],
    }


def search_gaap_ifrs_standards(
    query: str,
    standard_type: str | None = None,
    top_k: int = 5,
    client_id: str = "system",
) -> list[dict[str, Any]]:
    """Search the GAAP/IFRS accounting standards knowledge base with citations."""
    framework = standard_type.upper() if standard_type else None
    results = retrieve_standard_chunks(
        query=query,
        top_k=top_k,
        framework=framework,
        client_id=client_id,
    )
    audit_logger.log_event(
        event_type="mcp_tool_call",
        client_id=client_id,
        actor="mcp_server",
        status="success",
        details={
            "tool": "search_gaap_ifrs_standards",
            "query": query[:150],
            "framework": framework,
            "hits": len(results),
        },
    )
    return [
        {
            "standard_id": r["document_id"],
            "filename": r["filename"],
            "framework": r["framework"],
            "standard_code": r["standard_code"],
            "section_title": r["section_title"],
            "page_number": r["page_number"],
            "score": r["score"],
            "content": r["content"],
        }
        for r in results
    ]


def retrieve_prior_year_workpapers(
    client_id: str,
    document_type: str | None = None,
    reporting_period: str | None = None,
) -> list[dict[str, Any]]:
    """Retrieve prior-year workpapers for a specific client and optional document type."""
    wps = document_service.list_workpapers(
        client_id=client_id,
        year_type="previous",
        document_type=document_type,
    )
    if reporting_period:
        wps = [w for w in wps if w.reporting_period == reporting_period]

    audit_logger.log_event(
        event_type="mcp_tool_call",
        client_id=client_id,
        actor="mcp_server",
        status="success",
        details={
            "tool": "retrieve_prior_year_workpapers",
            "document_type": document_type,
            "count": len(wps),
        },
    )
    return [
        {
            "document_id": w.document_id,
            "filename": w.filename,
            "document_type": w.document_type,
            "reporting_period": w.reporting_period,
            "page_count": w.page_count,
            "sections": [s.model_dump() for s in w.sections],
            "extracted_content": w.extracted_content,
        }
        for w in wps
    ]


def retrieve_relevant_document_references(
    query: str,
    client_id: str,
    document_id: str | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Retrieve exact page and section citations from client workpapers."""
    validate_query_safety(query, active_client_id=client_id)
    results = retrieve_workpaper_chunks(
        query=query,
        client_id=client_id,
        document_id=document_id,
        top_k=top_k,
    )
    audit_logger.log_event(
        event_type="mcp_tool_call",
        client_id=client_id,
        actor="mcp_server",
        document_id=document_id,
        status="success",
        details={
            "tool": "retrieve_relevant_document_references",
            "hits": len(results),
        },
    )
    return [
        {
            "reference": f"{r['filename']} | Page {r['page_number']}, {r['section_title']}",
            "document_id": r["document_id"],
            "page_number": r["page_number"],
            "section_title": r["section_title"],
            "score": r["score"],
            "excerpt": r["content"][:400],
        }
        for r in results
    ]
