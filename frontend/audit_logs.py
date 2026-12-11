"""Compliance Audit Logs page displaying immutable activity and approval history."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend.styles import render_page_banner
from guardrails.audit_logger import audit_logger


def render_audit_logs_page(client_id: str) -> None:
    render_page_banner(
        "Audit Logs",
        f"Client: {client_id} | Activity, review, and approval history",
    )

    col1, col2 = st.columns(2)
    with col1:
        scope = st.radio(
            "Tenant Scope",
            options=[client_id, "All (Admin View)"],
            horizontal=True,
        )
    with col2:
        event_filter = st.selectbox(
            "Event Type Filter",
            options=[
                "All",
                "workpaper_upload",
                "standard_upload",
                "review_started",
                "review_completed",
                "finding_flagged",
                "reviewer_decision",
                "mcp_tool_call",
                "security_alert",
            ],
        )

    logs = audit_logger.get_logs(
        client_id=None if scope.startswith("All") else client_id,
        event_type=None if event_filter == "All" else event_filter,
        limit=250,
    )

    if not logs:
        st.info("No audit log entries found for the selected filter.")
        return

    df = pd.DataFrame(
        [
            {
                "Timestamp (UTC)": l["timestamp"][:19].replace("T", " "),
                "Client": l["client_id"],
                "Event Type": l["event_type"],
                "Actor": l["actor"],
                "Document ID": l["document_id"] or "-",
                "Status": l["status"],
                "Details": str(l["details"])[:160],
            }
            for l in logs
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)
