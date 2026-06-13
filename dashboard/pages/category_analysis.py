"""Dashboard 3 — Category Analysis."""

from __future__ import annotations

import sys
from pathlib import Path

_root = Path(__file__).resolve().parents[2]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

import streamlit as st

from dashboard.components.charts import (
    draw_category_donut,
    draw_category_ranking_bar,
    draw_category_trend_lines,
    draw_stacked_area,
)
from dashboard.components.filters import (
    init_session_defaults,
    render_category_multiselect,
    render_date_range_filter,
)
from dashboard.components.kpi_cards import render_kpi_row
from dashboard.components.navigation import render_freshness_footer, render_page_header, render_sidebar_branding
from dashboard.queries import CATEGORY_RANKINGS, CATEGORY_SHARE, CATEGORY_TIMESERIES
from dashboard.utils.db import run_query
from dashboard.utils.transforms import apply_rolling_average, filter_categories
from dashboard.utils.diagnostics import DiagnosticsTracker

tracker = DiagnosticsTracker("Category Analysis")
diag_placeholder = st.empty()

init_session_defaults()
render_sidebar_branding()
render_page_header("Category Analysis", "Editorial coverage distribution and momentum")

start_date, end_date = render_date_range_filter()
params = {"start_date": start_date, "end_date": end_date, "snapshot_date": end_date}

df_ts = run_query(CATEGORY_TIMESERIES, params)
tracker.log_query("CATEGORY_TIMESERIES", df_ts)
categories = df_ts["category"].unique().tolist() if not df_ts.empty else []
selected_cats = render_category_multiselect(categories)
normalize = st.sidebar.toggle("Normalise stacked area (100%)", value=False)

if not df_ts.empty:
    df_filtered = filter_categories(df_ts, selected_cats)
    df_rank = run_query(CATEGORY_RANKINGS, params)
    tracker.log_query("CATEGORY_RANKINGS", df_rank)
    df_share = run_query(CATEGORY_SHARE, params)
    tracker.log_query("CATEGORY_SHARE", df_share)

    if not df_rank.empty:
        snap = df_rank.head(4)
        metrics = [
            {
                "label": str(row.category).title(),
                "value": f"{int(row.article_count):,}",
                "delta": f"{row.growth_rate:.1f}% DoD" if row.growth_rate is not None else None,
            }
            for row in snap.itertuples()
        ]
        metrics.append({"label": "Categories Tracked", "value": f"{df_rank['category'].nunique()}"})
        render_kpi_row(metrics[:5])

    st.plotly_chart(
        draw_stacked_area(df_filtered, normalize=normalize),
        width="stretch",
    )
    tracker.log_chart("draw_stacked_area")

    row_l, row_r = st.columns([2, 3])
    with row_l:
        if not df_share.empty:
            share_filtered = filter_categories(df_share, selected_cats)
            st.plotly_chart(draw_category_donut(share_filtered), width="stretch")
            tracker.log_chart("draw_category_donut")
    with row_r:
        df_rolling = apply_rolling_average(df_filtered, "category", "article_count")
        st.plotly_chart(
            draw_category_trend_lines(df_rolling, y_col="rolling_7d"),
            width="stretch",
        )
        tracker.log_chart("draw_category_trend_lines")

    rank_filtered = filter_categories(df_rank, selected_cats) if not df_rank.empty else df_rank
    if not rank_filtered.empty:
        st.plotly_chart(draw_category_ranking_bar(rank_filtered), width="stretch")
        tracker.log_chart("draw_category_ranking_bar")
        cat_event = st.dataframe(
            rank_filtered,
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="cat_rank_select",
        )
        if cat_event.selection.rows:
            st.session_state.selected_category = rank_filtered.iloc[cat_event.selection.rows[0]]["category"]
else:
    st.info("No category trend data for the selected period.")

render_freshness_footer()
tracker.display(diag_placeholder)

