"""Sidebar branding, navigation helpers, and drill-down utilities."""

from __future__ import annotations

import streamlit as st

from dashboard.utils.db import clear_query_cache, get_freshness


def render_sidebar_branding() -> None:
    st.sidebar.title("News Intelligence")
    st.sidebar.caption("Indian News Analytics Platform")
    if st.sidebar.button("Refresh Data", width="stretch"):
        clear_query_cache()
        st.rerun()
    st.sidebar.caption(f"Fact tables: {get_freshness()}")


def render_page_header(title: str, subtitle: str = "") -> None:
    st.title(title)
    if subtitle:
        st.markdown(subtitle)


def drill_down_button(
    label: str,
    state_key: str,
    value: str,
    target_page: str,
    button_key: str,
) -> None:
    if st.button(label, key=button_key):
        st.session_state[state_key] = value
        st.switch_page(target_page)


def render_freshness_footer() -> None:
    st.caption(f"Warehouse last updated: {get_freshness()}")
