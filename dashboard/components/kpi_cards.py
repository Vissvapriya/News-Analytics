"""Reusable KPI metric row components."""

from __future__ import annotations

import streamlit as st


def render_kpi_row(metrics: list[dict]) -> None:
    """
    Render a row of KPI cards.

    Each metric dict: {"label", "value", "delta" (optional), "help" (optional)}
    """
    if not metrics:
        return
    cols = st.columns(len(metrics))
    for col, metric in zip(cols, metrics):
        with col:
            st.metric(
                label=metric["label"],
                value=metric["value"],
                delta=metric.get("delta"),
                help=metric.get("help"),
            )
