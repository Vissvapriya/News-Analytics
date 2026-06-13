"""Cached database access for Streamlit dashboards."""

from __future__ import annotations

import streamlit as st

from database.database_manager import DatabaseManager
from dashboard.utils.constants import CACHE_TTL_SECONDS


@st.cache_resource
def get_db_manager() -> DatabaseManager:
    return DatabaseManager()


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner="Loading warehouse data…")
def run_query(query: str, params: dict | None = None):
    """Execute a read-only query and return a DataFrame."""
    import pandas as pd

    dm = get_db_manager()
    try:
        return dm.fetch(query, params=params or {})
    except Exception as exc:
        st.error(f"Database query failed: {exc}")
        return pd.DataFrame()


def clear_query_cache() -> None:
    run_query.clear()
    get_date_bounds.clear()
    get_freshness.clear()


@st.cache_data(ttl=CACHE_TTL_SECONDS)
def get_date_bounds() -> tuple:
    """Return (min_date, max_date) from fact_topic_trends, falling back to news_enriched."""
    from datetime import date

    # Eagerly try to get dates from fact tables to align default filters with analytics data
    df = run_query(
        "SELECT MIN(trend_date) AS min_d, MAX(trend_date) AS max_d "
        "FROM fact_topic_trends"
    )
    if not df.empty and df["min_d"].iloc[0] is not None:
        return df["min_d"].iloc[0], df["max_d"].iloc[0]

    # Fallback if fact tables are empty
    df = run_query(
        "SELECT MIN(published_at::date) AS min_d, MAX(published_at::date) AS max_d "
        "FROM news_enriched"
    )
    if df.empty or df["min_d"].iloc[0] is None:
        today = date.today()
        return today, today
    return df["min_d"].iloc[0], df["max_d"].iloc[0]


@st.cache_data(ttl=CACHE_TTL_SECONDS)
def get_freshness() -> str:
    df = run_query("SELECT MAX(computed_at) AS last_run FROM fact_topic_trends")
    if df.empty or df["last_run"].iloc[0] is None:
        return "Unknown"
    return str(df["last_run"].iloc[0])
