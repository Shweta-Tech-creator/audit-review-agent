"""Shared enterprise styling and UI helper components for the Streamlit dashboard."""

from __future__ import annotations

import streamlit as st

ENTERPRISE_CSS = """
<style>
/* App canvas */
.stApp {
    background-color: #F6F8F7;
    color: #1A2421;
}

[data-testid="stMainBlockContainer"],
[data-testid="stAppViewContainer"] > section.main .block-container,
.main .block-container {
    padding-top: 1.25rem !important;
    padding-bottom: 2rem !important;
    padding-left: 1.5rem !important;
    padding-right: 1.5rem !important;
    max-width: 100% !important;
}

/* Remove empty top header strip */
header[data-testid="stHeader"],
[data-testid="stToolbar"] {
    display: none !important;
    height: 0 !important;
}

/* Main area typography & form controls (scoped to avoid overriding buttons/tags) */
[data-testid="stMain"] h1,
[data-testid="stMain"] h2,
[data-testid="stMain"] h3,
[data-testid="stMain"] h4 {
    color: #0D3B22;
}
[data-testid="stMain"] [data-testid="stWidgetLabel"] p,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] p,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] li,
[data-testid="stMain"] [role="radiogroup"] label p,
[data-testid="stMain"] [data-testid="stTab"] p {
    color: #1A2421;
}
[data-testid="stMain"] [data-testid="stCaptionContainer"] p {
    color: #4F6357;
}
[data-testid="stMain"] [data-testid="stExpander"] summary p {
    color: #0D3B22;
    font-weight: 600;
}
[data-testid="stMain"] input,
[data-testid="stMain"] textarea {
    background-color: #FFFFFF !important;
    color: #1A2421 !important;
}
[data-testid="stMain"] [data-baseweb="select"] > div {
    background-color: #FFFFFF !important;
    border-color: #C6D5CC !important;
}
[data-testid="stMain"] [data-baseweb="select"] div,
[data-testid="stMain"] [data-baseweb="select"] span {
    color: #1A2421;
}
[data-testid="stMain"] [data-baseweb="select"] svg {
    fill: #1A2421 !important;
}

/* Primary & form submit buttons: force crisp white text on dark green */
button[kind="primary"],
button[kind="primaryFormSubmit"],
[data-testid="stFormSubmitButton"] button[kind="primary"],
[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"],
[data-testid="baseButton-primary"],
[data-testid="baseButton-primaryFormSubmit"] {
    background-color: #0D4F2B !important;
    border-color: #0D4F2B !important;
    color: #FFFFFF !important;
}
button[kind="primary"] *,
button[kind="primaryFormSubmit"] *,
[data-testid="stFormSubmitButton"] button[kind="primary"] *,
[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"] *,
[data-testid="baseButton-primary"] *,
[data-testid="baseButton-primaryFormSubmit"] * {
    color: #FFFFFF !important;
}
button[kind="primary"]:hover,
button[kind="primaryFormSubmit"]:hover,
[data-testid="baseButton-primary"]:hover,
[data-testid="baseButton-primaryFormSubmit"]:hover {
    background-color: #146B3B !important;
    border-color: #146B3B !important;
}

/* Secondary buttons */
button[kind="secondary"],
[data-testid="baseButton-secondary"] {
    background-color: #FFFFFF !important;
    border: 1px solid #C6D5CC !important;
    color: #0D3B22 !important;
}
button[kind="secondary"] *,
[data-testid="baseButton-secondary"] * {
    color: #0D3B22 !important;
}

/* Multiselect filter tags: crisp white text on dark green */
[data-baseweb="tag"],
[data-testid="stMain"] [data-baseweb="select"] [data-baseweb="tag"] {
    background-color: #0D4F2B !important;
    color: #FFFFFF !important;
}
[data-baseweb="tag"] span,
[data-testid="stMain"] [data-baseweb="select"] [data-baseweb="tag"] span,
[data-baseweb="tag"] svg {
    color: #FFFFFF !important;
    fill: #FFFFFF !important;
}

/* File uploader dropzone */
[data-testid="stFileUploaderDropzone"] {
    background-color: #FFFFFF !important;
    border: 1px dashed #8BB39C !important;
    color: #1A2421 !important;
}
[data-testid="stFileUploaderDropzone"] span,
[data-testid="stFileUploaderDropzone"] small {
    color: #4F6357 !important;
}

/* Inline code citations in main content */
[data-testid="stMain"] code,
.main code {
    background-color: #EAF2ED !important;
    color: #0D3B22 !important;
    border: 1px solid #CFE0D6;
    padding: 2px 6px;
    border-radius: 4px;
    font-size: 0.85em;
}

/* Dropdown popovers rendered at document root */
[data-baseweb="popover"],
[data-baseweb="popover"] ul,
[data-baseweb="menu"] {
    background-color: #FFFFFF !important;
    color: #1A2421 !important;
}
[data-baseweb="menu"] li {
    color: #1A2421 !important;
}
[data-baseweb="menu"] li:hover {
    background-color: #EAF2ED !important;
}

/* Sidebar styling */
section[data-testid="stSidebar"] {
    background-color: #0D3B22 !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {
    padding-top: 0.75rem !important;
    padding-bottom: 0 !important;
    height: auto !important;
    margin-bottom: 0 !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"],
section[data-testid="stSidebar"] .block-container {
    padding-top: 0.5rem !important;
    padding-left: 1.25rem !important;
    padding-right: 1.25rem !important;
}
section[data-testid="stSidebar"] h1,
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3,
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] span {
    color: #F4F8F6 !important;
}
section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {
    color: #CFE3D8 !important;
    font-weight: 600 !important;
}

/* Sidebar selectbox: clean white input with dark-green text & chevron */
section[data-testid="stSidebar"] [data-baseweb="select"] > div {
    background-color: #FFFFFF !important;
    border: 1px solid #8BB39C !important;
    border-radius: 6px !important;
}
section[data-testid="stSidebar"] [data-baseweb="select"] div,
section[data-testid="stSidebar"] [data-baseweb="select"] span,
section[data-testid="stSidebar"] [data-baseweb="select"] input {
    color: #0D3B22 !important;
    -webkit-text-fill-color: #0D3B22 !important;
    font-weight: 600 !important;
}
section[data-testid="stSidebar"] [data-baseweb="select"] svg {
    fill: #0D3B22 !important;
    color: #0D3B22 !important;
}

/* Metric KPI cards */
.kpi-card {
    background: #FFFFFF;
    border: 1px solid #DCE5DF;
    border-top: 4px solid #0D4F2B;
    border-radius: 8px;
    padding: 16px 18px;
    min-height: 112px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 1px 3px rgba(13, 79, 43, 0.06);
}
.kpi-label {
    font-size: 0.78rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: #556B5E !important;
    margin-bottom: 6px;
}
.kpi-value {
    font-size: 1.85rem;
    font-weight: 700;
    color: #0D3B22 !important;
    line-height: 1.1;
}
.kpi-sub {
    font-size: 0.75rem;
    color: #6B7E73 !important;
    margin-top: 4px;
}

/* Status badges */
.badge {
    display: inline-block;
    padding: 2px 9px;
    border-radius: 12px;
    font-size: 0.74rem;
    font-weight: 600;
    text-transform: uppercase;
}
.badge-high { background: #FDE8E8; color: #9B1C1C !important; border: 1px solid #F8B4B4; }
.badge-medium { background: #FEF3C7; color: #92400E !important; border: 1px solid #FCD34D; }
.badge-low { background: #E0F2FE; color: #075985 !important; border: 1px solid #7DD3FC; }
.badge-info { background: #E5E7EB; color: #374151 !important; border: 1px solid #D1D5DB; }

/* Section header banner */
.page-banner {
    background: #FFFFFF;
    border-left: 5px solid #0D4F2B;
    border-radius: 6px;
    padding: 14px 18px;
    margin-bottom: 18px;
    border-top: 1px solid #E2EAE5;
    border-right: 1px solid #E2EAE5;
    border-bottom: 1px solid #E2EAE5;
}
.page-banner h2 {
    margin: 0;
    font-size: 1.35rem;
    color: #0D3B22 !important;
}
.page-banner p {
    margin: 4px 0 0 0;
    font-size: 0.88rem;
    color: #4F6357 !important;
}
</style>
"""


def inject_enterprise_css() -> None:
    st.markdown(ENTERPRISE_CSS, unsafe_allow_html=True)


def render_page_banner(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="page-banner">
            <h2>{title}</h2>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str | int, sub: str = "") -> None:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def severity_badge(severity: str) -> str:
    sev = (severity or "info").lower()
    cls = f"badge-{sev}" if sev in ("high", "medium", "low", "info") else "badge-info"
    return f'<span class="badge {cls}">{sev}</span>'
