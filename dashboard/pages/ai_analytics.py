"""Dashboard 6 — AI Analytics (Gemini Text-to-SQL)."""

from __future__ import annotations

import sys
from pathlib import Path

_root = Path(__file__).resolve().parents[2]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

import streamlit as st

from dashboard.components.filters import init_session_defaults
from dashboard.components.kpi_cards import render_kpi_row
from dashboard.components.navigation import render_freshness_footer, render_page_header, render_sidebar_branding
from dashboard.utils.constants import EXAMPLE_AI_QUESTIONS
from dashboard.utils.gemini_client import get_gemini_api_key, is_gemini_configured
from genai.chart_generator import generate_auto_chart
from genai.insight_generator import generate_insights
from genai.query_executor import execute_safe_query
from genai.sql_validator import validate_sql_safety
from genai.text_to_sql import generate_sql
from dashboard.utils.diagnostics import DiagnosticsTracker

tracker = DiagnosticsTracker("AI Analytics")
diag_placeholder = st.empty()

init_session_defaults()
render_sidebar_branding()
render_page_header(
    "AI Analytics",
    "Ask natural-language questions — Gemini generates SQL, charts, and insights",
)

if not is_gemini_configured():
    st.error(
        "GEMINI_API_KEY is not configured. Add it to your `.env` file to use AI Analytics.",
        icon="🔑",
    )
    st.code("GEMINI_API_KEY=your_key_here", language="bash")
    st.stop()

api_key = get_gemini_api_key()
row_limit = st.sidebar.slider("Max rows", 5, 100, 20, key="ai_row_limit")
include_chart = st.sidebar.toggle("Auto-generate chart", value=True)

example = st.sidebar.selectbox("Example questions", [""] + EXAMPLE_AI_QUESTIONS)
if example and st.sidebar.button("Use example"):
    st.session_state.ai_pending_prompt = example

if st.sidebar.button("Clear chat"):
    st.session_state.ai_chat_history = []
    st.rerun()

chat_col, result_col = st.columns([2, 5])

with chat_col:
    st.subheader("Conversation")
    for msg in st.session_state.ai_chat_history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

pending = st.session_state.pop("ai_pending_prompt", None)
prompt = st.chat_input("Ask about Indian news data…") or pending

if prompt:
    st.session_state.ai_chat_history.append({"role": "user", "content": prompt})

    with result_col:
        with st.spinner("Generating SQL…"):
            try:
                sql = generate_sql(prompt, api_key)
            except Exception as exc:
                st.error(f"Gemini API error: {exc}")
                st.stop()

        is_valid, err = validate_sql_safety(sql)
        if not is_valid:
            st.error(f"SQL validation failed: {err}")
            st.code(sql, language="sql")
            st.stop()

        with st.spinner("Querying warehouse…"):
            df, exec_err = execute_safe_query(sql, row_limit=row_limit)
            tracker.log_query("AI_GENERATED_SQL", df, success=not exec_err, err_msg=exec_err)
        if exec_err:
            st.error(f"Query execution failed: {exec_err}")
            st.code(sql, language="sql")
            st.stop()

        with st.spinner("Generating insights…"):
            try:
                insights = generate_insights(df, prompt, api_key)
            except Exception as exc:
                insights = f"Insights unavailable: {exc}"

        chart = generate_auto_chart(df, prompt) if include_chart else None
        if chart is not None:
            tracker.log_chart("generate_auto_chart", success=True)

        tab_chart, tab_data, tab_insight, tab_sql = st.tabs(["Chart", "Data", "Insights", "SQL"])

        with tab_chart:
            if chart is not None:
                st.plotly_chart(chart, width="stretch")
            else:
                st.info("No chart auto-selected for this result shape.")

        with tab_data:
            if not df.empty:
                st.dataframe(df, width="stretch", hide_index=True)
                st.download_button(
                    "Download CSV",
                    data=df.to_csv(index=False),
                    file_name="ai_query_results.csv",
                    mime="text/csv",
                )
                if len(df) == 1 and len(df.columns) <= 4:
                    render_kpi_row([
                        {"label": c, "value": str(df[c].iloc[0])} for c in df.columns
                    ])
            else:
                st.warning("Query returned no rows.")

        with tab_insight:
            st.markdown(insights)

        with tab_sql:
            st.code(sql, language="sql")

        if not df.empty:
            drill_cols = {
                "topic_cluster": ("pages/trending_topics.py", "selected_topic"),
                "state_name": ("pages/state_analysis.py", "selected_state"),
                "source_name": ("pages/publisher_analysis.py", "selected_source"),
                "category": ("pages/category_analysis.py", "selected_category"),
            }
            for col, (page, state_key) in drill_cols.items():
                if col in df.columns:
                    val = df[col].iloc[0]
                    if val and st.button(f"Explore {col}: {val}", key=f"drill_{col}"):
                        st.session_state[state_key] = val
                        st.switch_page(page)

        st.session_state.ai_chat_history.append({"role": "assistant", "content": insights})
        st.rerun()
elif not st.session_state.ai_chat_history:
    with result_col:
        st.info("Ask a question to generate SQL, visualisations, and insights.")

render_freshness_footer()
tracker.display(diag_placeholder)

