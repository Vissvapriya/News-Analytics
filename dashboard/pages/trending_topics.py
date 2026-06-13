"""Dashboard 2 — Trending Topics."""

from __future__ import annotations

import sys
from pathlib import Path

_root = Path(__file__).resolve().parents[2]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

import streamlit as st

from dashboard.components.charts import (
    draw_topic_heatmap,
    draw_topic_timeline,
    draw_trend_leaderboard,
    draw_velocity_scatter,
)
from dashboard.components.filters import init_session_defaults, render_date_range_filter
from dashboard.components.kpi_cards import render_kpi_row
from dashboard.components.navigation import render_freshness_footer, render_page_header, render_sidebar_branding
from dashboard.queries import (
    EMERGING_TOPICS,
    TOPIC_ARTICLES,
    TOPIC_LIST,
    TOPIC_TIMELINE,
    TREND_HEATMAP,
    TREND_LEADERBOARD,
    TREND_MATRIX,
)
from dashboard.utils.db import run_query
from dashboard.utils.transforms import build_heatmap_pivot, rank_topics_latest
from dashboard.utils.diagnostics import DiagnosticsTracker

tracker = DiagnosticsTracker("Trending Topics")
diag_placeholder = st.empty()

init_session_defaults()
render_sidebar_branding()
render_page_header("Trending Topics", "Narrative velocity, trend scores, and emerging signals")

start_date, end_date = render_date_range_filter()
params = {"start_date": start_date, "end_date": end_date, "snapshot_date": end_date}

min_score = st.sidebar.slider("Min Trend Score", 0, 500, 0, key="tt_min_score")

df_matrix = run_query(TREND_MATRIX, params)
tracker.log_query("TREND_MATRIX", df_matrix)
df_lb = run_query(TREND_LEADERBOARD, params)
tracker.log_query("TREND_LEADERBOARD", df_lb)
if min_score > 0 and not df_lb.empty:
    df_lb = df_lb[df_lb["trend_score"].fillna(0) >= min_score]

if not df_lb.empty:
    render_kpi_row([
        {"label": "Active Topics Today", "value": f"{len(df_lb):,}"},
        {
            "label": "Top Trend Score",
            "value": f"{df_lb['trend_score'].max():,.0f}",
            "delta": str(df_lb.iloc[0]["topic_cluster"])[:40],
        },
        {"label": "Avg Growth Rate", "value": f"{df_lb['growth_rate'].mean():.1f}%"},
    ])

df_emerging = run_query(EMERGING_TOPICS, params)
tracker.log_query("EMERGING_TOPICS", df_emerging)
emerging_count = len(df_emerging[df_emerging["status"] == "emerging"]) if not df_emerging.empty else 0
st.sidebar.metric("Emerging Signals", emerging_count)

tab_lb, tab_hm, tab_em, tab_dd = st.tabs(
    ["Leaderboard", "Heatmap", "Emerging Radar", "Topic Deep-Dive"]
)

with tab_lb:
    if not df_lb.empty:
        df_lb = rank_topics_latest(df_lb)
        st.plotly_chart(draw_trend_leaderboard(df_lb), width="stretch")
        tracker.log_chart("draw_trend_leaderboard")
        if not df_matrix.empty:
            st.plotly_chart(draw_velocity_scatter(df_matrix.head(100)), width="stretch")
            tracker.log_chart("draw_velocity_scatter")
        lb_event = st.dataframe(
            df_lb,
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="tt_lb_select",
        )
        if lb_event.selection.rows:
            st.session_state.selected_topic = df_lb.iloc[lb_event.selection.rows[0]]["topic_cluster"]
    else:
        st.info("No topic trend data for the selected period.")

with tab_hm:
    df_hm = run_query(TREND_HEATMAP, params)
    tracker.log_query("TREND_HEATMAP", df_hm)
    if not df_hm.empty:
        pivot = build_heatmap_pivot(df_hm)
        st.plotly_chart(draw_topic_heatmap(pivot), width="stretch")
        tracker.log_chart("draw_topic_heatmap")
    else:
        st.info("Insufficient data for heatmap.")

with tab_em:
    if not df_emerging.empty:
        st.dataframe(df_emerging, width="stretch", hide_index=True)
        em_event = st.dataframe(
            df_emerging[["topic_cluster", "status", "sample_headline", "growth_rate"]],
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="tt_em_select",
        )
        if em_event.selection.rows:
            st.session_state.selected_topic = df_emerging.iloc[em_event.selection.rows[0]]["topic_cluster"]
    else:
        st.info("No emerging topics in the selected period.")

with tab_dd:
    df_topics_list = run_query(TOPIC_LIST, params)
    tracker.log_query("TOPIC_LIST", df_topics_list)
    topic_options = df_topics_list["topic_cluster"].tolist() if not df_topics_list.empty else []
    if not topic_options:
        st.info("No topics available.")
    else:
        default_idx = 0
        if st.session_state.selected_topic in topic_options:
            default_idx = topic_options.index(st.session_state.selected_topic)
        topic = st.selectbox("Select Topic", options=topic_options, index=default_idx)
        timeline_params = {**params, "topic": topic}
        df_tl = run_query(TOPIC_TIMELINE, timeline_params)
        tracker.log_query("TOPIC_TIMELINE", df_tl)
        if not df_tl.empty:
            st.plotly_chart(draw_topic_timeline(df_tl, topic), width="stretch")
            tracker.log_chart("draw_topic_timeline")
        df_articles = run_query(TOPIC_ARTICLES, timeline_params)
        tracker.log_query("TOPIC_ARTICLES", df_articles)
        if not df_articles.empty:
            st.dataframe(df_articles, width="stretch", hide_index=True)

render_freshness_footer()
tracker.display(diag_placeholder)

