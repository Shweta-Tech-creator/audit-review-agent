"""High-level RAG retriever returning cited workpaper and standard chunks."""

from __future__ import annotations

from typing import Any

from guardrails.security import validate_query_safety
from rag.vector_store import VectorStoreManager, vector_store


def _format_chroma_results(raw: dict[str, Any]) -> list[dict[str, Any]]:
    docs = (raw.get("documents") or [[]])[0]
    metas = (raw.get("metadatas") or [[]])[0]
    dists = (raw.get("distances") or [[]])[0]
    ids = (raw.get("ids") or [[]])[0]

    formatted: list[dict[str, Any]] = []
    for idx, doc_text in enumerate(docs):
        meta = metas[idx] if idx < len(metas) and metas[idx] else {}
        dist = dists[idx] if idx < len(dists) else 1.0
        chunk_id = ids[idx] if idx < len(ids) else f"chunk_{idx}"
        score = max(0.0, round(1.0 - float(dist), 4))
        formatted.append(
            {
                "chunk_id": chunk_id,
                "content": doc_text,
                "score": score,
                "document_id": meta.get("document_id", ""),
                "filename": meta.get("filename", ""),
                "page_number": meta.get("page_number", 1),
                "section_title": meta.get("section_title", "General"),
                "reporting_period": meta.get("reporting_period", ""),
                "year_type": meta.get("year_type", ""),
                "client_id": meta.get("client_id", ""),
                "framework": meta.get("framework", ""),
                "standard_code": meta.get("standard_code", ""),
                "metadata": meta,
            }
        )
    return formatted


def retrieve_workpaper_chunks(
    query: str,
    client_id: str,
    top_k: int = 5,
    document_id: str | None = None,
    year_type: str | None = None,
    reporting_period: str | None = None,
    store: VectorStoreManager | None = None,
) -> list[dict[str, Any]]:
    """Retrieve relevant workpaper chunks for a specific client/tenant."""
    validate_query_safety(query, active_client_id=client_id)
    vs = store or vector_store
    raw = vs.query_workpapers(
        query=query,
        client_id=client_id,
        top_k=top_k,
        document_id=document_id,
        year_type=year_type,
        reporting_period=reporting_period,
    )
    return _format_chroma_results(raw)


def retrieve_standard_chunks(
    query: str,
    top_k: int = 5,
    framework: str | None = None,
    client_id: str = "system",
    store: VectorStoreManager | None = None,
) -> list[dict[str, Any]]:
    """Retrieve relevant GAAP/IFRS standard clauses with citations."""
    validate_query_safety(query, active_client_id=client_id)
    vs = store or vector_store
    raw = vs.query_standards(
        query=query,
        top_k=top_k,
        framework=framework,
    )
    return _format_chroma_results(raw)
