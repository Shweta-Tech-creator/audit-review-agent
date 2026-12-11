"""Unit tests for document extraction, chunking, and ChromaDB RAG retrieval."""

from __future__ import annotations

from pathlib import Path

from rag.document_loader import extract_document
from rag.text_splitter import split_sections_into_chunks
from rag.vector_store import VectorStoreManager
from rag.retriever import retrieve_standard_chunks, retrieve_workpaper_chunks
from tests.sample_dataset import build_docx_bytes, build_pdf_bytes


def test_pdf_and_docx_extraction(tmp_path: Path) -> None:
    pdf_bytes = build_pdf_bytes(
        "Test Revenue Workpaper",
        [("1. OBJECTIVE", "Test revenue cutoff for FY2025 ($5,000,000).")],
    )
    pdf_path = tmp_path / "sample.pdf"
    pdf_path.write_bytes(pdf_bytes)
    sections, full_text, pages = extract_document(pdf_path)
    assert pages >= 1
    assert len(sections) >= 1
    assert "5,000,000" in full_text

    docx_bytes = build_docx_bytes(
        "Test Inventory Workpaper",
        [("1. SCOPE", "Verify inventory valuation at lower of cost or NRV.")],
    )
    docx_path = tmp_path / "sample.docx"
    docx_path.write_bytes(docx_bytes)
    d_sections, d_text, _ = extract_document(docx_path)
    assert len(d_sections) >= 1
    assert "NRV" in d_text


def test_chromadb_tenant_isolation_and_standards_retrieval(tmp_path: Path) -> None:
    store = VectorStoreManager(persist_dir=tmp_path / "chroma")

    wp_chunks_a = split_sections_into_chunks(
        sections=extract_document(
            _write_temp(tmp_path / "a.txt", "Revenue recognized upon customer delivery.")
        )[0],
        base_metadata={
            "document_id": "wp_a",
            "filename": "wp_a.txt",
            "client_id": "client_alpha",
            "reporting_period": "FY2025",
            "year_type": "current",
        },
    )
    wp_chunks_b = split_sections_into_chunks(
        sections=extract_document(
            _write_temp(tmp_path / "b.txt", "Secret Beta Corp merger acquisition balance.")
        )[0],
        base_metadata={
            "document_id": "wp_b",
            "filename": "wp_b.txt",
            "client_id": "client_beta",
            "reporting_period": "FY2025",
            "year_type": "current",
        },
    )
    store.add_workpaper_chunks(wp_chunks_a + wp_chunks_b)

    alpha_hits = retrieve_workpaper_chunks(
        query="merger acquisition",
        client_id="client_alpha",
        top_k=5,
        store=store,
    )
    assert all(h["client_id"] == "client_alpha" for h in alpha_hits)
    assert not any("Beta Corp" in h["content"] for h in alpha_hits)

    std_chunks = split_sections_into_chunks(
        sections=extract_document(
            _write_temp(tmp_path / "asc606.txt", "ASC 606 transfer of control to customer.")
        )[0],
        base_metadata={
            "document_id": "std_606",
            "filename": "asc606.txt",
            "framework": "GAAP",
            "standard_code": "ASC 606",
            "title": "Revenue",
        },
    )
    store.add_standard_chunks(std_chunks)
    std_hits = retrieve_standard_chunks(query="transfer of control", top_k=3, store=store)
    assert len(std_hits) >= 1
    assert std_hits[0]["standard_code"] == "ASC 606"


def _write_temp(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    return path
