"""Main Streamlit entry point for the Audit Workpaper Review application."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from frontend.audit_logs import render_audit_logs_page
from frontend.dashboard import render_dashboard
from frontend.findings import render_findings_page
from frontend.review import render_review_page
from frontend.standards import render_standards_page
from frontend.styles import inject_enterprise_css
from frontend.upload import render_upload_page

st.set_page_config(
    page_title="Audit Workpaper Review",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_enterprise_css()

PAGES = [
    "Dashboard",
    "Document Upload",
    "Standards Library",
    "Workpaper Review",
    "Findings & Review Notes",
    "Audit Logs",
]

with st.sidebar:
    st.markdown("### Audit Review")
    st.markdown("---")

    client_id = st.selectbox(
        "Client Tenant",
        options=[
            "client_acme_corp",
            "client_northstar_retail",
            "client_meridian_tech",
        ],
        index=0,
    )

    selected_page = st.radio("Navigation", options=PAGES)

if selected_page == "Dashboard":
    render_dashboard(client_id)
elif selected_page == "Document Upload":
    render_upload_page(client_id)
elif selected_page == "Standards Library":
    render_standards_page(client_id)
elif selected_page == "Workpaper Review":
    render_review_page(client_id)
elif selected_page == "Findings & Review Notes":
    render_findings_page(client_id)
elif selected_page == "Audit Logs":
    render_audit_logs_page(client_id)
