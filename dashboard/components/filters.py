"""Shared sidebar filter components."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from dashboard.utils.db import get_date_bounds


def init_session_defaults() -> None:
    defaults = {
        "date_range": None,
        "selected_topic": None,
        "selected_category": None,
        "selected_state": None,
        "selected_source": None,
        "ai_chat_history": [],
        "active_tab": None,
    }
    for key, default in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = default


def render_date_range_filter(key: str = "date_range") -> tuple[date, date]:
    min_d, max_d = get_date_bounds()
    default_start = max(min_d, max_d - timedelta(days=30))
    current = st.session_state.get(key)
    default_value = current if current else (default_start, max_d)

    selected = st.sidebar.date_input(
        "Date Range",
        value=default_value,
        min_value=min_d,
        max_value=max_d,
        key=f"date_input_{key}",
    )

    if isinstance(selected, tuple) and len(selected) == 2:
        st.session_state[key] = selected
        return selected[0], selected[1]
    if isinstance(selected, date):
        st.session_state[key] = (selected, selected)
        return selected, selected
    return default_start, max_d


def render_category_multiselect(categories: list[str], key: str = "cat_filter") -> list[str]:
    if not categories:
        return []
    return st.sidebar.multiselect(
        "Categories",
        options=sorted(c for c in categories if c),
        default=[],
        key=key,
    )


def render_sentiment_filter(key: str = "sentiment_filter") -> list[str]:
    return st.sidebar.multiselect(
        "Sentiment",
        options=["positive", "neutral", "negative"],
        default=[],
        key=key,
    )


def render_region_filter(key: str = "region_filter") -> str:
    return st.sidebar.selectbox(
        "Region",
        options=["All", "North", "South", "East", "West", "North-East"],
        key=key,
    )


def render_min_articles_slider(
    label: str = "Min Articles",
    default: int = 0,
    max_val: int = 100,
    key: str = "min_articles",
) -> int:
    return st.sidebar.slider(label, min_value=0, max_value=max_val, value=default, key=key)
