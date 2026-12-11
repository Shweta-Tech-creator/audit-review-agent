"""Dashboard overview page showing KPIs, charts, and recent audit activity."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.styles import render_kpi_card, render_page_banner
from guardrails.audit_logger import audit_logger
from services.document_service import document_service


def render_dashboard(client_id: str) -> None:
    render_page_banner(
        "Dashboard",
        f"Client: {client_id}",
    )

    workpapers = document_service.list_workpapers(client_id=client_id)
    review_notes = document_service.list_review_notes(client_id=client_id)
    logs = audit_logger.get_logs(client_id=client_id, limit=25)

    total_wps = len(workpapers)
    completed_reviews = sum(1 for r in review_notes if r.reviewer_status == "approved")
    pending_reviews = sum(
        1 for r in review_notes if r.reviewer_status in ("pending_approval", "changes_requested")
    )
    all_inconsistencies = [inc for r in review_notes for inc in r.inconsistencies]
    total_flagged = len(all_inconsistencies)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Uploaded Workpapers", total_wps, "Current & prior year")
    with c2:
        render_kpi_card("Completed Reviews", completed_reviews, "Senior reviewer approved")
    with c3:
        render_kpi_card("Pending Reviews", pending_reviews, "Awaiting human sign-off")
    with c4:
        render_kpi_card("Flagged Inconsistencies", total_flagged, "Evidence-backed issues")

    st.markdown("---")

    col_left, col_right = st.columns(2, gap="medium")

    with col_left:
        with st.container(border=True):
            st.subheader("Inconsistencies by Severity")
            if all_inconsistencies:
                sev_counts = (
                    pd.Series([i.severity.upper() for i in all_inconsistencies])
                    .value_counts()
                    .reset_index()
                )
                sev_counts.columns = ["Severity", "Count"]
                fig = px.bar(
                    sev_counts,
                    x="Severity",
                    y="Count",
                    color="Severity",
                    color_discrete_map={
                        "HIGH": "#B91C1C",
                        "MEDIUM": "#D97706",
                        "LOW": "#0284C7",
                        "INFO": "#6B7280",
                    },
                )
                fig.update_layout(
                    margin=dict(l=20, r=20, t=20, b=50),
                    height=300,
                    showlegend=False,
                    plot_bgcolor="#FFFFFF",
                    paper_bgcolor="#FFFFFF",
                )
                st.plotly_chart(fig, width="stretch")
            else:
                st.info("No inconsistencies flagged yet. Run an AI Workpaper Review to populate analytics.")

    with col_right:
        with st.container(border=True):
            st.subheader("Workpapers by Category & Period")
            if workpapers:
                wp_df = pd.DataFrame(
                    [
                        {
                            "Audit Area": w.document_type.replace("_", " ").title(),
                            "Year": w.year_type.title(),
                            "Period": w.reporting_period,
                        }
                        for w in workpapers
                    ]
                )
                fig2 = px.histogram(
                    wp_df,
                    x="Audit Area",
                    color="Year",
                    barmode="group",
                    color_discrete_map={"Current": "#0D4F2B", "Previous": "#6BA383"},
                    labels={"count": "Count"},
                )
                fig2.update_layout(
                    yaxis_title="Count",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                    margin=dict(l=20, r=20, t=30, b=50),
                    height=300,
                    plot_bgcolor="#FFFFFF",
                    paper_bgcolor="#FFFFFF",
                )
                st.plotly_chart(fig2, width="stretch")
            else:
                st.info("Upload current-year or previous-year workpapers to view distribution.")

    with st.container(border=True):
        st.subheader("Recent Activity")
        if logs:
            df_logs = pd.DataFrame(
                [
                    {
                        "Timestamp": l["timestamp"][:19].replace("T", " "),
                        "Event": l["event_type"],
                        "Actor": l["actor"],
                        "Document ID": l["document_id"] or "-",
                        "Status": l["status"],
                    }
                    for l in logs[:12]
                ]
            )
            st.dataframe(df_logs, width="stretch", hide_index=True)
        else:
            st.info("No recent activity recorded for this client.")
