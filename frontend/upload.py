"""Document Upload page for current-year and previous-year audit workpapers."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend.styles import render_page_banner
from services.document_service import document_service

DOC_TYPES = [
    "revenue_recognition",
    "inventory",
    "ar_allowance",
    "leases",
    "ppe",
    "general",
]


def render_upload_page(client_id: str) -> None:
    render_page_banner(
        "Document Upload",
        f"Client: {client_id} | Upload current-year and prior-year workpapers (PDF, DOCX)",
    )

    col1, col2 = st.columns([1.1, 1])

    with col1:
        st.subheader("Upload Audit Workpaper")
        with st.form("workpaper_upload_form", clear_on_submit=True):
            uploaded_file = st.file_uploader(
                "Select Workpaper File (PDF, DOCX, TXT)",
                type=["pdf", "docx", "txt", "md"],
            )
            year_type = st.radio(
                "Workpaper Period Type",
                options=["current", "previous"],
                format_func=lambda x: "Current-Year Workpaper" if x == "current" else "Previous-Year Workpaper",
                horizontal=True,
            )
            doc_type = st.selectbox("Audit Area / Document Type", options=DOC_TYPES)
            reporting_period = st.text_input(
                "Reporting Period",
                value="FY2025" if year_type == "current" else "FY2024",
            )
            actor = st.text_input("Uploaded By (Auditor Name)", value="Senior Associate")
            submitted = st.form_submit_button("Ingest & Index Workpaper", type="primary")

        if submitted:
            if not uploaded_file:
                st.error("Please select a file to upload.")
            else:
                with st.spinner("Extracting text, sanitizing untrusted input, and indexing in ChromaDB..."):
                    wp = document_service.ingest_workpaper(
                        file_bytes=uploaded_file.getvalue(),
                        filename=uploaded_file.name,
                        client_id=client_id,
                        document_type=doc_type,
                        reporting_period=reporting_period.strip() or "FY2025",
                        year_type=year_type,
                        actor=actor.strip() or "auditor",
                    )
                if wp.processing_status == "processed":
                    st.success(
                        f"Processed '{wp.filename}' ({wp.document_id}) — {len(wp.sections)} sections extracted across {wp.page_count} page(s)."
                    )
                    flags = (wp.metadata or {}).get("injection_flags") or []
                    if flags:
                        st.warning(
                            f"Security Guardrail: Neutralized suspicious instruction pattern(s): {', '.join(flags)}"
                        )
                else:
                    st.error(
                        f"Processing failed for '{wp.filename}': {(wp.metadata or {}).get('error', 'Unknown error')}"
                    )

    with col2:
        st.subheader("Uploaded Workpapers")
        wps = document_service.list_workpapers(client_id=client_id)
        if not wps:
            st.info("No workpapers uploaded for this client yet.")
        else:
            df = pd.DataFrame(
                [
                    {
                        "ID": w.document_id,
                        "Filename": w.filename,
                        "Type": w.document_type,
                        "Year": w.year_type,
                        "Period": w.reporting_period,
                        "Pages": w.page_count,
                        "Status": w.processing_status,
                    }
                    for w in wps
                ]
            )
            st.dataframe(df, width="stretch", hide_index=True)

            selected_id = st.selectbox(
                "Inspect Extracted Sections",
                options=[w.document_id for w in wps],
                format_func=lambda wid: next(
                    (f"{w.filename} ({w.year_type} | {w.reporting_period})" for w in wps if w.document_id == wid),
                    wid,
                ),
            )
            selected_wp = next((w for w in wps if w.document_id == selected_id), None)
            if selected_wp:
                with st.expander(f"Sections in {selected_wp.filename} ({len(selected_wp.sections)})", expanded=False):
                    for sec in selected_wp.sections:
                        st.markdown(f"**Page {sec.page_number} — {sec.title}**")
                        st.text(sec.content[:600] + ("..." if len(sec.content) > 600 else ""))
