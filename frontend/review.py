"""AI Workpaper Review page executing the LangGraph multi-agent workflow."""

from __future__ import annotations

import streamlit as st

from agents.graph import run_workpaper_review
from frontend.styles import render_page_banner, severity_badge
from services.document_service import document_service


def render_review_page(client_id: str) -> None:
    render_page_banner(
        "Workpaper Review",
        f"Client: {client_id} | Completeness, standards compliance, and prior-year comparison",
    )

    current_wps = document_service.list_workpapers(client_id=client_id, year_type="current")
    if not current_wps:
        st.info("No current-year workpapers uploaded for this client. Go to 'Document Upload' first.")
        return

    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        selected_id = st.selectbox(
            "Select Current-Year Workpaper",
            options=[w.document_id for w in current_wps],
            format_func=lambda wid: next(
                (f"{w.filename} ({w.document_type} | {w.reporting_period})" for w in current_wps if w.document_id == wid),
                wid,
            ),
        )
    selected_wp = next(w for w in current_wps if w.document_id == selected_id)
    with col2:
        reporting_period = st.text_input("Reporting Period", value=selected_wp.reporting_period)
    with col3:
        actor = st.text_input("Initiated By", value="Audit Senior")

    if st.button("Run AI Workpaper Review", type="primary"):
        with st.status("Executing LangGraph Multi-Agent Audit Review...", expanded=True) as status_box:
            st.write("1. Loading workpaper & verifying tenant isolation...")
            st.write("2. Retrieving applicable GAAP/IFRS standards via MCP Server...")
            st.write("3. Running parallel Completeness, Standards, and Prior-Year Comparison agents...")
            result = run_workpaper_review(
                workpaper_id=selected_id,
                client_id=client_id,
                reporting_period=reporting_period.strip(),
                actor=actor.strip() or "auditor",
            )
            st.session_state["last_review_result"] = result
            if result.get("workflow_status") == "failed":
                status_box.update(label="Workflow Failed", state="error")
            else:
                status_box.update(
                    label="Review Complete — Submitted for Senior Reviewer Approval",
                    state="complete",
                )

    result = st.session_state.get("last_review_result")
    if not result or result.get("workpaper_id") != selected_id:
        return

    if result.get("errors"):
        for err in result["errors"]:
            st.error(err)

    with st.expander("Workflow Execution Trace", expanded=False):
        for step_msg in result.get("execution_log", []):
            st.markdown(f"- {step_msg}")

    tab_comp, tab_std, tab_cmp = st.tabs(
        ["Completeness Checks", "Standards Compliance", "Prior-Year Comparison"]
    )

    with tab_comp:
        comp = result.get("completeness_results") or {}
        st.write(comp.get("summary", ""))
        c_left, c_right = st.columns(2)
        with c_left:
            st.markdown("**Present Elements**")
            for el in comp.get("present_elements", []):
                st.markdown(f"- [x] {el}")
        with c_right:
            st.markdown("**Missing Elements**")
            if comp.get("missing_elements"):
                for el in comp["missing_elements"]:
                    st.markdown(f"- [ ] {el}")
            else:
                st.success("All required documentation elements present.")

    with tab_std:
        std = result.get("standards_results") or {}
        st.write(std.get("summary", ""))
        if not std.get("standards_verified"):
            st.warning("Standards verification incomplete: upload relevant GAAP/IFRS documents in Standards Library.")
        if std.get("cited_standards"):
            st.markdown("**Cited Standard Clauses:**")
            for c in std["cited_standards"]:
                st.markdown(f"- `{c}`")
        for f in std.get("findings", []):
            st.markdown(
                f"{severity_badge(f['severity'])} **{f['description']}**  \n"
                f"*Workpaper:* `{f['workpaper_reference']}` | *Standard:* `{f['standard_reference']}`",
                unsafe_allow_html=True,
            )

    with tab_cmp:
        cmp_res = result.get("comparison_results") or {}
        st.write(cmp_res.get("summary", ""))
        if cmp_res.get("variances"):
            st.markdown("**Observed Year-over-Year Variances:**")
            for v in cmp_res["variances"]:
                st.markdown(f"- {v}")
        for f in cmp_res.get("findings", []):
            st.markdown(
                f"{severity_badge(f['severity'])} **{f['description']}**  \n"
                f"*Evidence:* {f['evidence']}",
                unsafe_allow_html=True,
            )
