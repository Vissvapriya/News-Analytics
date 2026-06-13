"""Dashboard 1 — Executive Overview."""

from __future__ import annotations

import sys
from pathlib import Path

_root = Path(__file__).resolve().parents[2]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

import streamlit as st

from dashboard.components.charts import (
    draw_category_donut,
    draw_state_choropleth,
    draw_top_topics_bar,
    draw_trend_timeline,
)
from dashboard.components.filters import init_session_defaults, render_date_range_filter
from dashboard.components.kpi_cards import render_kpi_row
from dashboard.components.navigation import render_freshness_footer, render_page_header, render_sidebar_branding
from dashboard.queries import (
    CATEGORY_DISTRIBUTION,
    KPI_METRICS,
    STATE_COVERAGE,
    TOP_PUBLISHERS,
    TOP_TOPICS,
    TREND_TIMELINE,
)
from dashboard.utils.db import run_query
from dashboard.utils.geo import get_geo_feature_key, load_india_geojson, normalise_state_names
from dashboard.utils.transforms import aggregate_timeline_with_ma, format_kpi_metrics
from dashboard.utils.diagnostics import DiagnosticsTracker

tracker = DiagnosticsTracker("Executive Overview")
diag_placeholder = st.empty()

"""==============================================================="""
from dashboard.utils.db import clear_query_cache

if st.button("CLEAR CACHE"):
    clear_query_cache()
    st.success("Cache cleared")

"""==============================================================="""

init_session_defaults()
render_sidebar_branding()
"""==================================================================================="""
"""render_page_header("Executive Overview", "Unified snapshot of the Indian news ecosystem")

start_date, end_date = render_date_range_filter()
params = {"start_date": start_date, "end_date": end_date}"""
"""============================================================"""

render_page_header("Executive Overview", "Unified snapshot of the Indian news ecosystem")

start_date, end_date = render_date_range_filter()

st.write("DEBUG DATE RANGE")
st.write("Start:", start_date)
st.write("End:", end_date)

params = {"start_date": start_date, "end_date": end_date}
"""======================================================================================="""
kpi_df = run_query(KPI_METRICS, params)
tracker.log_query("KPI_METRICS", kpi_df)
if not kpi_df.empty:
    render_kpi_row(format_kpi_metrics(kpi_df.iloc[0]))

row1_l, row1_r = st.columns([3, 2])
with row1_l:
    df_topics = run_query(TOP_TOPICS, params)
    tracker.log_query("TOP_TOPICS", df_topics)
    if not df_topics.empty:
        st.plotly_chart(draw_top_topics_bar(df_topics), width="stretch")
        tracker.log_chart("draw_top_topics_bar")
        topic_event = st.dataframe(
            df_topics,
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="overview_topic_select",
        )
        if topic_event.selection.rows:
            idx = topic_event.selection.rows[0]
            st.session_state.selected_topic = df_topics.iloc[idx]["topic_cluster"]
            if st.button("Explore topic →", key="drill_topic"):
                st.switch_page("pages/trending_topics.py")

with row1_r:
    df_cats = run_query(CATEGORY_DISTRIBUTION, params)
    tracker.log_query("CATEGORY_DISTRIBUTION", df_cats)
    if not df_cats.empty:
        st.plotly_chart(draw_category_donut(df_cats), width="stretch")
        tracker.log_chart("draw_category_donut")

df_timeline = run_query(TREND_TIMELINE, params)
tracker.log_query("TREND_TIMELINE", df_timeline)
if not df_timeline.empty:
    df_timeline = aggregate_timeline_with_ma(df_timeline)
    st.plotly_chart(draw_trend_timeline(df_timeline), width="stretch")
    tracker.log_chart("draw_trend_timeline")

row2_l, row2_r = st.columns([11, 9])
with row2_l:
    df_states = run_query(STATE_COVERAGE, params)
    tracker.log_query("STATE_COVERAGE", df_states)
    if not df_states.empty:
        try:
            geojson = load_india_geojson()
            feature_key = get_geo_feature_key(geojson)
            df_map = normalise_state_names(df_states)
            st.plotly_chart(
                draw_state_choropleth(df_map, geojson, feature_key),
                width="stretch",
            )
            tracker.log_chart("draw_state_choropleth")
        except Exception as exc:
            st.warning(f"Map unavailable: {exc}. Showing table instead.")
            st.dataframe(df_states, width="stretch", hide_index=True)
            tracker.log_chart("draw_state_choropleth", success=False, err_msg=str(exc))

with row2_r:
    df_publishers = run_query(TOP_PUBLISHERS, params)
    tracker.log_query("TOP_PUBLISHERS", df_publishers)
    if not df_publishers.empty:
        st.subheader("Top Publishers")
        pub_event = st.dataframe(
            df_publishers,
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="overview_pub_select",
        )
        if pub_event.selection.rows:
            idx = pub_event.selection.rows[0]
            st.session_state.selected_source = df_publishers.iloc[idx]["source_name"]
            if st.button("View publisher →", key="drill_pub"):
                st.switch_page("pages/publisher_analysis.py")

render_freshness_footer()
tracker.display(diag_placeholder)

