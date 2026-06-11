"""Streamlit entry point — Indian News Intelligence Platform."""

from __future__ import annotations

import sys
from pathlib import Path

_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

import streamlit as st

from dashboard.components.filters import init_session_defaults
from dashboard.components.navigation import render_sidebar_branding

st.set_page_config(
    page_title="Indian News Intelligence",
    page_icon="📰",
    layout="wide",
    initial_sidebar_state="expanded",
)

init_session_defaults()
render_sidebar_branding()

st.title("Indian News Intelligence Platform")
st.markdown(
    "Real-time analytics across **topics**, **categories**, **states**, and **publishers** "
    "— powered by the PostgreSQL warehouse and Gemini AI."
)

st.markdown("### Dashboards")
col1, col2, col3 = st.columns(3)
with col1:
    st.page_link("pages/overview.py", label="Executive Overview", icon="📊")
    st.page_link("pages/trending_topics.py", label="Trending Topics", icon="🔥")
with col2:
    st.page_link("pages/category_analysis.py", label="Category Analysis", icon="📂")
    st.page_link("pages/state_analysis.py", label="State Analysis", icon="🗺️")
with col3:
    st.page_link("pages/publisher_analysis.py", label="Publisher Analysis", icon="📰")
    st.page_link("pages/ai_analytics.py", label="AI Analytics", icon="🤖")

st.info("Select a dashboard from the sidebar or links above.", icon="👈")

st.markdown("---")
st.caption(
    "Data pipeline: ingestion → cleaning → NLP enrichment → topic clustering → fact tables"
)
