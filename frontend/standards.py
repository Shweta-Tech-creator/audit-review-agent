"""Standards Library page for uploading, browsing, and searching GAAP/IFRS standards."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend.styles import render_page_banner
from mcp_server import tools as mcp_tools
from services.document_service import document_service


def render_standards_page(client_id: str) -> None:
    render_page_banner(
        "Standards Library",
        "Upload and search GAAP / IFRS accounting standards",
    )

    col_up, col_search = st.columns([1, 1.2])

    with col_up:
        st.subheader("Upload Standard Document")
        with st.form("standard_upload_form", clear_on_submit=True):
            std_file = st.file_uploader(
                "Select Standard Document (PDF, DOCX, TXT, MD)",
                type=["pdf", "docx", "txt", "md"],
            )
            framework = st.selectbox("Framework", options=["GAAP", "IFRS", "OTHER"])
            standard_code = st.text_input("Standard Code", placeholder="e.g., ASC 606 or IFRS 15")
            title = st.text_input("Standard Title", placeholder="e.g., Revenue from Contracts with Customers")
            submitted = st.form_submit_button("Add to Standards Library", type="primary")

        if submitted:
            if not std_file or not standard_code.strip() or not title.strip():
                st.error("Please provide a file, standard code, and title.")
            else:
                with st.spinner("Indexing accounting standard clauses in ChromaDB..."):
                    std = document_service.ingest_standard(
                        file_bytes=std_file.getvalue(),
                        filename=std_file.name,
                        framework=framework,
                        standard_code=standard_code,
                        title=title,
                    )
                st.success(
                    f"Indexed {std.framework} {std.standard_code} ({len(std.sections)} sections)."
                )

    with col_search:
        st.subheader("Search Standards & Clauses")
        query = st.text_input(
            "Semantic Search Query",
            placeholder="e.g., transfer of control performance obligation or net realizable value",
        )
        fw_filter = st.selectbox("Filter Framework", options=["All", "GAAP", "IFRS"])
        if st.button("Search Standards") and query.strip():
            hits = mcp_tools.search_gaap_ifrs_standards(
                query=query.strip(),
                standard_type=None if fw_filter == "All" else fw_filter,
                top_k=5,
                client_id=client_id,
            )
            if not hits:
                st.warning("No matching standard clauses found. Upload standards to populate the library.")
            else:
                for h in hits:
                    with st.expander(
                        f"{h['framework']} {h['standard_code']} | {h['section_title']} (Score: {h['score']:.2f})",
                        expanded=True,
                    ):
                        st.caption(f"Source: {h['filename']} | Page {h['page_number']}")
                        st.write(h["content"])

    st.markdown("---")
    st.subheader("Indexed Standards Catalog")
    standards = document_service.list_standards()
    if not standards:
        st.info("No accounting standards uploaded yet.")
    else:
        df = pd.DataFrame(
            [
                {
                    "Standard ID": s.standard_id,
                    "Framework": s.framework,
                    "Code": s.standard_code,
                    "Title": s.title,
                    "Filename": s.filename,
                    "Sections": len(s.sections),
                }
                for s in standards
            ]
        )
        st.dataframe(df, width="stretch", hide_index=True)
