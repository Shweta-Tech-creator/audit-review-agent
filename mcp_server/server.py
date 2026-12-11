"""Custom MCP Server exposing audit workpaper and standards tools via FastMCP."""

from __future__ import annotations

from typing import Any

try:
    from mcp.server.mcpserver import MCPServer

    mcp = MCPServer("audit-workpaper-review-mcp")
except ImportError:
    from mcp.server.fastmcp import FastMCP  # type: ignore[no-redef]

    mcp = FastMCP("audit-workpaper-review-mcp")

from mcp_server import tools as audit_tools


@mcp.tool()
def search_uploaded_workpapers(
    query: str,
    client_id: str,
    reporting_period: str | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Search uploaded audit workpapers for a specific client/tenant."""
    return audit_tools.search_uploaded_workpapers(
        query=query,
        client_id=client_id,
        reporting_period=reporting_period,
        top_k=top_k,
    )


@mcp.tool()
def retrieve_workpaper_sections(
    document_id: str,
    client_id: str,
    section_query: str | None = None,
) -> dict[str, Any]:
    """Retrieve structured sections from a specific audit workpaper."""
    return audit_tools.retrieve_workpaper_sections(
        document_id=document_id,
        client_id=client_id,
        section_query=section_query,
    )


@mcp.tool()
def search_gaap_ifrs_standards(
    query: str,
    standard_type: str | None = None,
    top_k: int = 5,
    client_id: str = "system",
) -> list[dict[str, Any]]:
    """Search GAAP and IFRS accounting standards with clause citations."""
    return audit_tools.search_gaap_ifrs_standards(
        query=query,
        standard_type=standard_type,
        top_k=top_k,
        client_id=client_id,
    )


@mcp.tool()
def retrieve_prior_year_workpapers(
    client_id: str,
    document_type: str | None = None,
    reporting_period: str | None = None,
) -> list[dict[str, Any]]:
    """Retrieve prior-year audit workpapers for year-over-year comparison."""
    return audit_tools.retrieve_prior_year_workpapers(
        client_id=client_id,
        document_type=document_type,
        reporting_period=reporting_period,
    )


@mcp.tool()
def retrieve_relevant_document_references(
    query: str,
    client_id: str,
    document_id: str | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Retrieve exact page and section citations from uploaded workpapers."""
    return audit_tools.retrieve_relevant_document_references(
        query=query,
        client_id=client_id,
        document_id=document_id,
        top_k=top_k,
    )


if __name__ == "__main__":
    mcp.run()
