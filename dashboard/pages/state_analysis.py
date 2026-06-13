"""Dashboard 4 — State Analysis."""

from __future__ import annotations

import sys
from pathlib import Path

_root = Path(__file__).resolve().parents[2]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

import streamlit as st

from dashboard.components.charts import (
    draw_state_category_stack,
    draw_state_choropleth,
    draw_state_heatmap,
    draw_state_topics_bar,
    draw_state_trend_line,
)
from dashboard.components.filters import (
    init_session_defaults,
    render_date_range_filter,
    render_min_articles_slider,
    render_region_filter,
)
from dashboard.components.kpi_cards import render_kpi_row
from dashboard.components.navigation import render_freshness_footer, render_page_header, render_sidebar_branding
from dashboard.queries import (
    STATE_HEATMAP,
    STATE_RANKINGS,
    STATE_TIMESERIES,
    STATE_TOP_TOPICS,
    STATE_TOTALS,
)
from dashboard.utils.constants import REGION_STATES
from dashboard.utils.db import run_query
from dashboard.utils.geo import get_geo_feature_key, load_india_geojson, normalise_state_names
from dashboard.utils.transforms import parse_category_breakdown
from dashboard.utils.diagnostics import DiagnosticsTracker

tracker = DiagnosticsTracker("State Analysis")
diag_placeholder = st.empty()

init_session_defaults()
render_sidebar_branding()
render_page_header("State Analysis", "Geographic news density and regional trends")

start_date, end_date = render_date_range_filter()
params = {"start_date": start_date, "end_date": end_date, "snapshot_date": end_date}
region = render_region_filter()
min_articles = render_min_articles_slider(default=0, max_val=50, key="state_min_art")

df_totals = run_query(STATE_TOTALS, params)
tracker.log_query("STATE_TOTALS", df_totals)
df_rank = run_query(STATE_RANKINGS, params)
tracker.log_query("STATE_RANKINGS", df_rank)

if region != "All" and not df_totals.empty:
    region_states = REGION_STATES.get(region, [])
    df_totals = df_totals[df_totals["state_name"].isin(region_states)]
    df_rank = df_rank[df_rank["state_name"].isin(region_states)]

if min_articles > 0 and not df_totals.empty:
    df_totals = df_totals[df_totals["article_count"] >= min_articles]
    df_rank = df_rank[df_rank["article_count"] >= min_articles]

if not df_rank.empty:
    ranked = df_rank.sort_values("article_count", ascending=False)
    growth = df_rank.sort_values("growth_rate", ascending=False, na_position="last")
    render_kpi_row([
        {
            "label": "Highest Coverage",
            "value": ranked.iloc[0]["state_name"],
            "delta": f"{int(ranked.iloc[0]['article_count']):,} articles",
        },
        {
            "label": "Fastest Growing",
            "value": growth.iloc[0]["state_name"],
            "delta": f"{growth.iloc[0]['growth_rate']:.1f}%" if growth.iloc[0]["growth_rate"] is not None else None,
        },
        {"label": "Top Topic (Leader)", "value": str(ranked.iloc[0].get("top_topic") or "—")},
        {"label": "States Active", "value": f"{len(ranked):,}"},
    ])

row_l, row_r = st.columns([3, 2])
with row_l:
    if not df_totals.empty:
        try:
            geojson = load_india_geojson()
            feature_key = get_geo_feature_key(geojson)
            df_map = normalise_state_names(df_totals)
            st.plotly_chart(
                draw_state_choropleth(df_map, geojson, feature_key),
                width="stretch",
            )
            tracker.log_chart("draw_state_choropleth")
        except Exception as exc:
            st.warning(f"Map unavailable: {exc}")
            tracker.log_chart("draw_state_choropleth", success=False, err_msg=str(exc))

with row_r:
    if not df_rank.empty:
        rank_event = st.dataframe(
            df_rank,
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="state_rank_select",
        )
        if rank_event.selection.rows:
            st.session_state.selected_state = df_rank.iloc[rank_event.selection.rows[0]]["state_name"]

state_options = df_rank["state_name"].tolist() if not df_rank.empty else []
if state_options:
    default_idx = 0
    if hasattr(st.session_state, "selected_state") and st.session_state.selected_state in state_options:
        default_idx = state_options.index(st.session_state.selected_state)
    selected_state = st.selectbox("State Deep-Dive", options=state_options, index=default_idx)
    state_params = {**params, "state": selected_state}

    col_a, col_b = st.columns(2)
    with col_a:
        df_st = run_query(STATE_TIMESERIES, state_params)
        tracker.log_query("STATE_TIMESERIES", df_st)
        if not df_st.empty:
            st.plotly_chart(draw_state_trend_line(df_st, selected_state), width="stretch")
            tracker.log_chart("draw_state_trend_line")
    with col_b:
        df_topics = run_query(STATE_TOP_TOPICS, state_params)
        tracker.log_query("STATE_TOP_TOPICS", df_topics)
        if not df_topics.empty:
            st.plotly_chart(draw_state_topics_bar(df_topics), width="stretch")
            tracker.log_chart("draw_state_topics_bar")
            if st.button("Explore top topic →", key="state_to_topic"):
                st.session_state.selected_topic = df_topics.iloc[0]["topic_cluster"]
                st.switch_page("pages/trending_topics.py")

    df_breakdown = parse_category_breakdown(df_rank[df_rank["state_name"] == selected_state])
    if not df_breakdown.empty:
        st.plotly_chart(
            draw_state_category_stack(df_breakdown, selected_state),
            width="stretch",
        )
        tracker.log_chart("draw_state_category_stack")

df_hm = run_query(STATE_HEATMAP, params)
tracker.log_query("STATE_HEATMAP", df_hm)
if not df_hm.empty and len(df_hm["state_name"].unique()) <= 20:
    pivot = df_hm.pivot(index="state_name", columns="trend_date", values="article_count").fillna(0)
    st.plotly_chart(draw_state_heatmap(pivot.head(15)), width="stretch")
    tracker.log_chart("draw_state_heatmap")

render_freshness_footer()
tracker.display(diag_placeholder)

