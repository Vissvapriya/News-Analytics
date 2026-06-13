"""Dashboard 5 — Publisher Analysis."""

from __future__ import annotations

import sys
from pathlib import Path

_root = Path(__file__).resolve().parents[2]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

import streamlit as st

from dashboard.components.charts import (
    draw_concentration_line,
    draw_publisher_bar,
    draw_publisher_treemap,
    draw_source_trend_lines,
    draw_topic_ownership_heatmap,
)
from dashboard.components.filters import init_session_defaults, render_date_range_filter, render_min_articles_slider
from dashboard.components.kpi_cards import render_kpi_row
from dashboard.components.navigation import render_freshness_footer, render_page_header, render_sidebar_branding
from dashboard.queries import (
    CONCENTRATION_TREND,
    PUBLISHER_LIST,
    PUBLISHER_RANKINGS,
    PUBLISHER_TREEMAP,
    TOPIC_OWNERSHIP,
)
from dashboard.utils.db import run_query
from dashboard.utils.transforms import classify_publisher_type, compute_publisher_share
from dashboard.utils.diagnostics import DiagnosticsTracker

tracker = DiagnosticsTracker("Publisher Analysis")
diag_placeholder = st.empty()

init_session_defaults()
render_sidebar_branding()
render_page_header("Publisher Analysis", "Publisher share, diversity, and topic ownership")

start_date, end_date = render_date_range_filter()
params = {"start_date": start_date, "end_date": end_date}
min_articles = render_min_articles_slider(default=1, max_val=100, key="pub_min_art")

df_pub = run_query(PUBLISHER_RANKINGS, params)
tracker.log_query("PUBLISHER_RANKINGS", df_pub)
if min_articles > 0 and not df_pub.empty:
    df_pub = df_pub[df_pub["article_count"] >= min_articles]

pub_type = st.sidebar.selectbox("Publisher Type", ["All", "Generalist", "Specialist", "Mixed"])
if not df_pub.empty and pub_type != "All":
    df_pub["publisher_type"] = df_pub.apply(classify_publisher_type, axis=1)
    df_pub = df_pub[df_pub["publisher_type"] == pub_type]

df_conc = run_query(CONCENTRATION_TREND, params)
tracker.log_query("CONCENTRATION_TREND", df_conc)

if not df_pub.empty:
    stats = compute_publisher_share(df_pub)
    conc_val = f"{df_conc['top5_share_pct'].iloc[-1]:.1f}%" if not df_conc.empty else "—"
    render_kpi_row([
        {
            "label": "Top Publisher",
            "value": stats.iloc[0]["source_name"],
            "delta": f"{stats.iloc[0]['share_pct']:.1f}% share",
        },
        {"label": "Active Sources", "value": f"{len(stats):,}"},
        {"label": "Top-5 Concentration", "value": conc_val},
        {"label": "Ecosystem Sentiment", "value": f"{stats['avg_sentiment'].mean():.2f}"},
    ])

    df_treemap = run_query(PUBLISHER_TREEMAP, params)
    tracker.log_query("PUBLISHER_TREEMAP", df_treemap)
    st.plotly_chart(draw_publisher_treemap(df_treemap), width="stretch")
    tracker.log_chart("draw_publisher_treemap")

    row_l, row_r = st.columns(2)
    with row_l:
        st.plotly_chart(draw_publisher_bar(stats), width="stretch")
        tracker.log_chart("draw_publisher_bar")
    with row_r:
        if not df_conc.empty:
            st.plotly_chart(draw_concentration_line(df_conc), width="stretch")
            tracker.log_chart("draw_concentration_line")

    df_sources_list = run_query(PUBLISHER_LIST, params)
    tracker.log_query("PUBLISHER_LIST", df_sources_list)
    all_sources = df_sources_list["source_name"].tolist() if not df_sources_list.empty else []
    default_sources = stats.head(5)["source_name"].tolist()
    if st.session_state.selected_source in all_sources:
        default_sources = [st.session_state.selected_source]

    selected_sources = st.multiselect(
        "Publishers for trend lines",
        options=all_sources,
        default=default_sources[:5] if default_sources else [],
    )

    if selected_sources:
        placeholders = ", ".join(f":src_{i}" for i in range(len(selected_sources)))
        trend_sql = f"""
            SELECT coverage_date, source_name, article_count, category_count, avg_sentiment
            FROM fact_source_coverage
            WHERE source_name IN ({placeholders})
              AND coverage_date BETWEEN :start_date AND :end_date
            ORDER BY coverage_date, source_name
        """
        trend_params = {**params, **{f"src_{i}": s for i, s in enumerate(selected_sources)}}
        df_trends = run_query(trend_sql, trend_params)
        tracker.log_query("PUBLISHER_TRENDS_IN_LIST", df_trends)
        if not df_trends.empty:
            st.plotly_chart(draw_source_trend_lines(df_trends), width="stretch")
            tracker.log_chart("draw_source_trend_lines")

    df_ownership = run_query(TOPIC_OWNERSHIP, params)
    tracker.log_query("TOPIC_OWNERSHIP", df_ownership)
    if not df_ownership.empty:
        top_sources = df_ownership.groupby("source_name")["article_count"].sum().nlargest(10).index
        top_topics = df_ownership.groupby("topic_cluster")["article_count"].sum().nlargest(15).index
        sub = df_ownership[
            df_ownership["source_name"].isin(top_sources)
            & df_ownership["topic_cluster"].isin(top_topics)
        ]
        pivot = sub.pivot_table(
            index="topic_cluster",
            columns="source_name",
            values="article_count",
            aggfunc="sum",
            fill_value=0,
        )
        st.plotly_chart(draw_topic_ownership_heatmap(pivot), width="stretch")
        tracker.log_chart("draw_topic_ownership_heatmap")

    pub_event = st.dataframe(
        stats,
        width="stretch",
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="pub_rank_select",
    )
    if pub_event.selection.rows:
        st.session_state.selected_source = stats.iloc[pub_event.selection.rows[0]]["source_name"]
else:
    st.info("No publisher coverage data for the selected period.")

render_freshness_footer()
tracker.display(diag_placeholder)

