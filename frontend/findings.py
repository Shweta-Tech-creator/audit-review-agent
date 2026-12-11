"""Findings, inconsistencies, review notes, and senior reviewer approval page."""

from __future__ import annotations

import json
import streamlit as st

from frontend.styles import render_page_banner, severity_badge
from guardrails.validation import can_finalize_or_export
from services.document_service import document_service


def render_findings_page(client_id: str) -> None:
    render_page_banner(
        "Findings & Review Notes",
        f"Client: {client_id} | Evidence-backed exceptions and senior reviewer sign-off",
    )

    notes_list = document_service.list_review_notes(client_id=client_id)
    if not notes_list:
        st.info("No review findings available yet. Run a Workpaper Review first.")
        return

    wps = {w.document_id: w for w in document_service.list_workpapers(client_id=client_id)}

    selected_rev_id = st.selectbox(
        "Select Workpaper Review",
        options=[n.review_id for n in notes_list],
        format_func=lambda rid: next(
            (
                f"{wps[n.workpaper_id].filename if n.workpaper_id in wps else n.workpaper_id} "
                f"({n.reporting_period} | {len(n.inconsistencies)} findings | {n.reviewer_status.replace('_', ' ').title()})"
                for n in notes_list
                if n.review_id == rid
            ),
            rid,
        ),
    )
    note = next(n for n in notes_list if n.review_id == selected_rev_id)

    tab_findings, tab_notes = st.tabs(["Inconsistencies & Citations", "Review Notes & Approval"])

    with tab_findings:
        sev_filter = st.multiselect(
            "Filter by Severity",
            options=["high", "medium", "low", "info"],
            default=["high", "medium", "low", "info"],
        )
        filtered = [i for i in note.inconsistencies if i.severity in sev_filter]

        if not filtered:
            st.success("No inconsistencies match the selected severity filter.")
        else:
            for idx, inc in enumerate(filtered, start=1):
                with st.container(border=True):
                    st.markdown(
                        f"#### {idx}. {inc.description} &nbsp; {severity_badge(inc.severity)}",
                        unsafe_allow_html=True,
                    )
                    c1, c2 = st.columns(2)
                    with c1:
                        st.markdown(f"**Issue Type:** `{inc.issue_type}`")
                        st.markdown(f"**Workpaper Reference:** `{inc.workpaper_reference}`")
                    with c2:
                        st.markdown(f"**Standard Clause:** `{inc.standard_reference}`")
                        st.markdown(f"**Issue ID:** `{inc.issue_id}`")

                    st.markdown(f"**Supporting Evidence:** {inc.evidence}")
                    st.info(f"**Suggested Reviewer Question:** {inc.suggested_question}")

    with tab_notes:
        st.markdown(
            f"**Review ID:** `{note.review_id}` | **Status:** `{note.reviewer_status.upper()}`"
        )
        if note.reviewer_name:
            st.caption(
                f"Last reviewed by {note.reviewer_name} at {note.reviewed_at} — "
                f"Comments: {note.reviewer_comments or 'None'}"
            )

        st.subheader("Summary")
        st.write(note.summary)

        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Missing Information")
            if note.missing_information:
                for item in note.missing_information:
                    st.markdown(f"- {item}")
            else:
                st.success("No missing workpaper sections flagged.")

        with c2:
            st.subheader("Standard References")
            for ref in note.standard_references:
                st.markdown(f"- `{ref}`")

        st.subheader("Suggested Reviewer Questions")
        if note.suggested_questions:
            for idx, q in enumerate(note.suggested_questions, start=1):
                st.markdown(f"{idx}. {q}")
        else:
            st.write("No follow-up questions generated.")

        st.markdown("---")
        st.subheader("Senior Reviewer Decision")
        with st.form(f"approval_form_{note.review_id}"):
            reviewer_name = st.text_input(
                "Senior Reviewer Name", value=note.reviewer_name or ""
            )
            decision = st.radio(
                "Decision",
                options=["approved", "changes_requested", "rejected"],
                format_func=lambda d: d.replace("_", " ").title(),
                horizontal=True,
            )
            comments = st.text_area(
                "Reviewer Comments", value=note.reviewer_comments or ""
            )
            submit_decision = st.form_submit_button(
                "Submit Reviewer Decision", type="primary"
            )

        if submit_decision:
            if not reviewer_name.strip():
                st.error("Senior Reviewer Name is required.")
            else:
                updated = document_service.update_reviewer_decision(
                    review_id=note.review_id,
                    client_id=client_id,
                    decision=decision,
                    reviewer_name=reviewer_name,
                    comments=comments,
                )
                st.success(
                    f"Review note updated to '{updated.reviewer_status.upper()}' by {updated.reviewer_name}."
                )
                st.rerun()

        st.markdown("---")
        allowed, reason = can_finalize_or_export(note)
        if allowed:
            st.download_button(
                label="Export Approved Review Notes (JSON)",
                data=json.dumps(note.model_dump(mode="json"), indent=2),
                file_name=f"{note.review_id}_approved_notes.json",
                mime="application/json",
            )
        else:
            st.warning(reason)
