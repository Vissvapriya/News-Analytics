# GenAI-Powered Indian News Intelligence Platform
## Streamlit Analytics Architecture & Engineering Guide

> **Version:** 2.0 — Production architecture for the Python/Streamlit analytics layer  
> **Replaces:** Power BI as the primary reporting interface  
> **Stack:** Streamlit · Plotly · Pandas · PostgreSQL · SQLAlchemy · Gemini API

---

## Table of Contents

1. [Platform Architecture](#1-platform-architecture)
2. [Shared Infrastructure](#2-shared-infrastructure)
3. [Dashboard 1 — Executive Overview](#3-dashboard-1--executive-overview)
4. [Dashboard 2 — Trending Topics](#4-dashboard-2--trending-topics)
5. [Dashboard 3 — Category Analysis](#5-dashboard-3--category-analysis)
6. [Dashboard 4 — State Analysis](#6-dashboard-4--state-analysis)
7. [Dashboard 5 — Publisher Analysis](#7-dashboard-5--publisher-analysis)
8. [Dashboard 6 — AI Analytics](#8-dashboard-6--ai-analytics)
9. [Cross-Dashboard Navigation](#9-cross-dashboard-navigation)
10. [Platform Performance & Security](#10-platform-performance--security)

---

## 1. Platform Architecture

### 1.1 High-Level Data Flow

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         WAREHOUSE (PostgreSQL)                              │
│  news_enriched │ topic_cluster │ fact_topic_trends │ fact_category_trends   │
│  fact_state_trends │ fact_source_coverage │ fact_entity_mentions            │
│  fact_emerging_topics                                                       │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │ SQLAlchemy (read-only pool)
                                   ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                    dashboard/utils/db.py                                    │
│         @st.cache_data(ttl=3600)  +  DatabaseManager.fetch()                │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │
          ┌────────────────────────┼────────────────────────┐
          ▼                        ▼                        ▼
   pages/overview.py      pages/trending_topics.py   pages/ai_analytics.py
   (pre-built SQL)        (fact tables)              (Gemini Text-to-SQL)
          │                        │                        │
          └────────────────────────┼────────────────────────┘
                                   ▼
                    components/charts.py  +  components/kpi_cards.py
                                   │
                                   ▼
                         Plotly figures → st.plotly_chart()
```

### 1.2 AI Analytics Flow (Dashboard 6)

```
User Question
     │
     ▼
genai/text_to_sql.py ──► Gemini API (schema-aware prompt)
     │
     ▼
genai/sql_validator.py ──► SELECT-only, forbidden-keyword blocklist
     │
     ▼
genai/query_executor.py ──► read-only DB connection, 30s timeout, LIMIT enforcement
     │
     ▼
pandas DataFrame
     │
     ├─► genai/chart_generator.py ──► Plotly auto-viz
     └─► genai/insight_generator.py ──► Gemini narrative summary
```

### 1.3 Design Philosophy

| Principle | Implementation |
|-----------|----------------|
| **Fact-table first** | Dashboards query pre-aggregated `fact_*` tables; `news_enriched` only for drill-downs and KPI totals |
| **Reuse pipeline infra** | `DatabaseManager` from `database/` — never duplicate connection logic |
| **Cache aggressively** | `@st.cache_data(ttl=3600)` on all warehouse reads; invalidate via filter-param keys |
| **Session-state drill-down** | Cross-page navigation via `st.session_state` + `st.switch_page()` |
| **Read-only AI layer** | Gemini SQL executor uses a DB user with `SELECT` only |

### 1.4 Recommended File Structure

```
dashboard/
│
├── .streamlit/
│   └── config.toml              # Obsidian dark theme
│
├── app.py                       # Entry point, session-state init, sidebar nav
│
├── pages/
│   ├── overview.py              # Dashboard 1
│   ├── trending_topics.py       # Dashboard 2
│   ├── category_analysis.py     # Dashboard 3
│   ├── state_analysis.py        # Dashboard 4
│   ├── publisher_analysis.py    # Dashboard 5
│   └── ai_analytics.py          # Dashboard 6
│
├── components/
│   ├── __init__.py
│   ├── kpi_cards.py             # render_kpi_row(), render_metric_card()
│   ├── charts.py                # All Plotly builders + apply_custom_theme()
│   ├── filters.py               # DateRangeFilter, CategoryFilter, StateFilter
│   └── navigation.py            # render_page_header(), drill_down_button()
│
├── queries/                     # Parameterised SQL strings (one file per dashboard)
│   ├── overview.sql
│   ├── trending_topics.sql
│   ├── category_analysis.sql
│   ├── state_analysis.sql
│   └── publisher_analysis.sql
│
└── utils/
    ├── __init__.py
    ├── db.py                    # Cached run_query() wrapper over DatabaseManager
    ├── transforms.py            # Shared Pandas helpers (shares, rolling avg, JSONB parse)
    ├── geo.py                   # India GeoJSON loader + state name normalisation
    └── constants.py             # Color palette, region groupings, cache TTLs

genai/                           # AI Analytics backend (imported by pages/ai_analytics.py)
├── __init__.py
├── text_to_sql.py               # Gemini prompt + SQL extraction
├── sql_validator.py             # Safety checks
├── query_executor.py            # Timeout + LIMIT enforcement
├── chart_generator.py           # Auto Plotly selection
├── insight_generator.py         # Narrative bullets
└── schema_context.py            # Table/column descriptions for LLM prompt
```

### 1.5 Theme Configuration (`.streamlit/config.toml`)

```toml
[theme]
primaryColor = "#66FCF1"
backgroundColor = "#0B0C10"
secondaryBackgroundColor = "#1F2833"
textColor = "#FFFFFF"
font = "sans serif"

[server]
headless = true
enableCORS = false

[browser]
gatherUsageStats = false
```

### 1.6 Shared Plotly Theme (`components/charts.py`)

```python
import plotly.express as px
import plotly.io as pio

OBSIDIAN_COLORWAY = ["#66FCF1", "#45A29E", "#C5A059", "#7C4DFF", "#FF5252", "#00E676"]

def apply_custom_theme(fig):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(31,40,51,0.8)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Segoe UI, sans-serif", color="#FFFFFF"),
        margin=dict(l=40, r=40, t=50, b=40),
        xaxis=dict(gridcolor="#2C353F", zeroline=False),
        yaxis=dict(gridcolor="#2C353F", zeroline=False),
        colorway=OBSIDIAN_COLORWAY,
        legend=dict(bgcolor="rgba(0,0,0,0)"),
    )
    return fig
```

### 1.7 Database Access Layer (`dashboard/utils/db.py`)

Integrate with the existing `DatabaseManager` — do **not** create a parallel connection stack.

```python
import sys
from pathlib import Path
import streamlit as st
import pandas as pd

# Project root on sys.path (dashboard/ is one level down)
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from database.database_manager import DatabaseManager
from config import get_db_settings

@st.cache_resource
def get_db_manager() -> DatabaseManager:
    return DatabaseManager()

@st.cache_data(ttl=3600, show_spinner="Loading warehouse data…")
def run_query(query: str, params: dict | None = None) -> pd.DataFrame:
    """Cached read-only query. Params must be hashable for cache key stability."""
    dm = get_db_manager()
    return dm.fetch(query, params=params or {})

def clear_query_cache():
    run_query.clear()
```

---

## 2. Shared Infrastructure

### 2.1 `app.py` — Entry Point

```python
import streamlit as st
from components.navigation import render_sidebar_branding

st.set_page_config(
    page_title="Indian News Intelligence",
    page_icon="📰",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Global session-state defaults (drill-down targets) ──
_DEFAULTS = {
    "date_range": None,          # tuple(date, date) set by filters
    "selected_topic": None,
    "selected_category": None,
    "selected_state": None,
    "selected_source": None,
    "ai_chat_history": [],
}
for key, default in _DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = default

render_sidebar_branding()

st.title("Indian News Intelligence Platform")
st.markdown(
    "Real-time analytics across **topics**, **categories**, **states**, and **publishers** "
    "— powered by the PostgreSQL warehouse and Gemini AI."
)
st.info("Select a dashboard from the sidebar to begin.", icon="👈")
```

### 2.2 Global Filter Component (`components/filters.py`)

```python
import streamlit as st
from datetime import date, timedelta
from utils.db import run_query

@st.cache_data(ttl=3600)
def get_date_bounds() -> tuple[date, date]:
    df = run_query(
        "SELECT MIN(published_at::date) AS min_d, MAX(published_at::date) AS max_d "
        "FROM news_enriched"
    )
    return df["min_d"].iloc[0], df["max_d"].iloc[0]

def render_date_range_filter(key: str = "date_range") -> tuple[date, date]:
    min_d, max_d = get_date_bounds()
    default_start = max(min_d, max_d - timedelta(days=30))
    selected = st.sidebar.date_input(
        "Date Range",
        value=(default_start, max_d),
        min_value=min_d,
        max_value=max_d,
        key=f"date_input_{key}",
    )
    if isinstance(selected, tuple) and len(selected) == 2:
        st.session_state[key] = selected
        return selected
    return (default_start, max_d)

def render_category_multiselect(categories: list[str]) -> list[str]:
    return st.sidebar.multiselect("Categories", options=sorted(categories), default=[])

def render_sentiment_filter() -> list[str]:
    return st.sidebar.multiselect(
        "Sentiment", options=["positive", "neutral", "negative"], default=[]
    )
```

### 2.3 KPI Card Component (`components/kpi_cards.py`)

```python
import streamlit as st

def render_kpi_row(metrics: list[dict]):
    """
    metrics: [{"label": str, "value": str|int, "delta": str|None, "help": str|None}]
    """
    cols = st.columns(len(metrics))
    for col, m in zip(cols, metrics):
        with col:
            st.metric(
                label=m["label"],
                value=m["value"],
                delta=m.get("delta"),
                help=m.get("help"),
            )
```

---

## 3. Dashboard 1 — Executive Overview

### 1. Business Objective

Provide C-suite and editorial leadership a single-pane view of the Indian news ecosystem: total content volume, active narrative clusters, geographic spread, category mix, momentum over time, and dominant publishers. This page answers: *"What is happening in Indian news right now, at a glance?"*

### 2. Required Tables

| Table | Role |
|-------|------|
| `news_enriched` | KPI totals, category distribution, state coverage |
| `fact_topic_trends` | Trend timeline (daily aggregate volume) |
| `fact_source_coverage` | Top publishers table |
| `fact_emerging_topics` | Emerging topics count KPI |

### 3. SQL Queries

**KPI Metrics (parameterised by date range):**

```sql
-- queries/overview.sql :: kpi_metrics
SELECT
    (SELECT COUNT(*)
     FROM news_enriched
     WHERE published_at::date BETWEEN :start_date AND :end_date)          AS total_articles,

    (SELECT COUNT(DISTINCT topic_cluster)
     FROM news_enriched
     WHERE topic_cluster IS NOT NULL
       AND published_at::date BETWEEN :start_date AND :end_date)          AS total_topics,

    (SELECT COUNT(DISTINCT source_name)
     FROM news_enriched
     WHERE published_at::date BETWEEN :start_date AND :end_date)          AS total_sources,

    (SELECT COUNT(DISTINCT detected_state)
     FROM news_enriched
     WHERE detected_state IS NOT NULL
       AND published_at::date BETWEEN :start_date AND :end_date)          AS total_states,

    (SELECT COUNT(*)
     FROM fact_emerging_topics
     WHERE status = 'emerging'
       AND detection_date BETWEEN :start_date AND :end_date)               AS emerging_count;
```

**Top 10 Topics (bar chart):**

```sql
SELECT topic_cluster, COUNT(*) AS article_count
FROM news_enriched
WHERE topic_cluster IS NOT NULL
  AND published_at::date BETWEEN :start_date AND :end_date
GROUP BY topic_cluster
ORDER BY article_count DESC
LIMIT 10;
```

**Category Distribution (pie/donut):**

```sql
SELECT COALESCE(category, 'Uncategorised') AS category,
       COUNT(*) AS article_count
FROM news_enriched
WHERE published_at::date BETWEEN :start_date AND :end_date
GROUP BY category
ORDER BY article_count DESC;
```

**State Coverage (choropleth):**

```sql
SELECT state_name, SUM(article_count) AS article_count
FROM fact_state_trends
WHERE trend_date BETWEEN :start_date AND :end_date
GROUP BY state_name
ORDER BY article_count DESC;
```

**Trend Timeline (daily ecosystem volume):**

```sql
SELECT trend_date,
       SUM(article_count) AS total_articles,
       COUNT(DISTINCT topic_cluster) AS active_topics
FROM fact_topic_trends
WHERE trend_date BETWEEN :start_date AND :end_date
GROUP BY trend_date
ORDER BY trend_date;
```

**Top Publishers:**

```sql
SELECT source_name,
       SUM(article_count) AS article_count,
       ROUND(AVG(avg_sentiment)::numeric, 3) AS avg_sentiment,
       MAX(top_category) AS dominant_category
FROM fact_source_coverage
WHERE coverage_date BETWEEN :start_date AND :end_date
GROUP BY source_name
ORDER BY article_count DESC
LIMIT 15;
```

### 4. Python Data Transformations

```python
# utils/transforms.py

def compute_share_pct(df: pd.DataFrame, count_col: str) -> pd.DataFrame:
    total = df[count_col].sum()
    df = df.copy()
    df["share_pct"] = (df[count_col] / total * 100).round(1) if total else 0
    return df

def format_kpi_metrics(row: pd.Series) -> list[dict]:
    return [
        {"label": "Total Articles",  "value": f"{row['total_articles']:,}"},
        {"label": "Active Topics",   "value": f"{row['total_topics']:,}"},
        {"label": "News Sources",    "value": f"{row['total_sources']:,}"},
        {"label": "States Covered",  "value": f"{row['total_states']:,}"},
        {"label": "Emerging Stories","value": f"{row['emerging_count']:,}",
         "help": "Topics with status = emerging in selected period"},
    ]

def aggregate_timeline_with_ma(df: pd.DataFrame, window: int = 7) -> pd.DataFrame:
    df = df.sort_values("trend_date")
    df["rolling_7d"] = df["total_articles"].rolling(window, min_periods=1).mean()
    return df
```

### 5. Plotly Visualizations

```python
# components/charts.py

def draw_top_topics_bar(df):
    fig = px.bar(
        df, x="article_count", y="topic_cluster", orientation="h",
        title="Top 10 Topics by Volume",
        labels={"article_count": "Articles", "topic_cluster": "Topic"},
        color="article_count", color_continuous_scale="Teal",
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"}, showlegend=False)
    return apply_custom_theme(fig)

def draw_category_donut(df):
    fig = px.pie(
        df, values="article_count", names="category", hole=0.45,
        title="Category Distribution",
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    return apply_custom_theme(fig)

def draw_state_choropleth(df, geojson):
  """df must have columns: state_name, article_count"""
    fig = px.choropleth(
        df, geojson=geojson, locations="state_name",
        featureidkey="properties.ST_NM",
        color="article_count", color_continuous_scale="Tealgrn",
        title="State Coverage Map",
    )
    fig.update_geos(fitbounds="locations", visible=False)
    return apply_custom_theme(fig)

def draw_trend_timeline(df):
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df["trend_date"], y=df["total_articles"],
        name="Daily Volume", mode="lines+markers", line=dict(color="#66FCF1"),
    ))
    if "rolling_7d" in df.columns:
        fig.add_trace(go.Scatter(
            x=df["trend_date"], y=df["rolling_7d"],
            name="7-Day Avg", mode="lines", line=dict(dash="dot", color="#C5A059"),
        ))
    fig.update_layout(title="News Volume Timeline", xaxis_title="Date", yaxis_title="Articles")
    return apply_custom_theme(fig)
```

### 6. KPI Cards

```python
from components.kpi_cards import render_kpi_row
from utils.transforms import format_kpi_metrics

kpi_df = run_query(KPI_SQL, params={"start_date": start, "end_date": end})
render_kpi_row(format_kpi_metrics(kpi_df.iloc[0]))
```

### 7. Streamlit Layout

```
┌──────────────────────────────────────────────────────────────────────────┐
│  📊 Executive Overview                              [Last refreshed: …]  │
├──────────────────────────────────────────────────────────────────────────┤
│  [KPI] [KPI] [KPI] [KPI] [KPI]                                           │
├───────────────────────────────┬──────────────────────────────────────────┤
│  Top Topics Bar (col 60%)     │  Category Donut (col 40%)                │
├───────────────────────────────┴──────────────────────────────────────────┤
│  Trend Timeline (full width)                                             │
├───────────────────────────────┬──────────────────────────────────────────┤
│  State Choropleth (col 55%)   │  Top Publishers Table (col 45%)          │
└───────────────────────────────┴──────────────────────────────────────────┘
```

```python
# pages/overview.py
st.set_page_config(page_title="Executive Overview", layout="wide")
start, end = render_date_range_filter()

render_kpi_row(...)

row1_l, row1_r = st.columns([3, 2])
with row1_l:
    st.plotly_chart(draw_top_topics_bar(df_topics), use_container_width=True)
with row1_r:
    st.plotly_chart(draw_category_donut(df_cats), use_container_width=True)

st.plotly_chart(draw_trend_timeline(df_timeline), use_container_width=True)

row2_l, row2_r = st.columns([11, 9])
with row2_l:
    st.plotly_chart(draw_state_choropleth(df_states, geojson), use_container_width=True)
with row2_r:
    st.dataframe(df_publishers, use_container_width=True, hide_index=True)
```

### 8. Filters

| Filter | Widget | Effect |
|--------|--------|--------|
| Date range | `st.sidebar.date_input` | All queries use `:start_date` / `:end_date` |
| Category | `st.sidebar.multiselect` | Optional `AND category = ANY(:categories)` on `news_enriched` queries |
| Min article threshold | `st.sidebar.slider` | Hides low-volume topics from bar chart |

### 9. Drill-Down Navigation

| Source Element | Target Page | Session State Key |
|----------------|-------------|-------------------|
| Topic bar click (via dataframe select) | Trending Topics | `selected_topic` |
| State on choropleth click | State Analysis | `selected_state` |
| Publisher row select | Publisher Analysis | `selected_source` |
| Emerging count KPI click | Trending Topics → Emerging tab | `active_tab = "emerging"` |

```python
# Drill-down from publisher table
event = st.dataframe(df_publishers, on_select="rerun", selection_mode="single", key="pub_select")
if event.selection.rows:
    st.session_state.selected_source = df_publishers.iloc[event.selection.rows[0]]["source_name"]
    st.switch_page("pages/publisher_analysis.py")
```

### 10. User Interactions

- Hover tooltips on all charts (Plotly default)
- Click-to-drill on tables via `st.dataframe` selection (Streamlit ≥ 1.35)
- "Refresh data" sidebar button calls `clear_query_cache()`
- Expandable "Data freshness" panel showing `MAX(computed_at)` from fact tables

### 11. Performance Considerations

- KPI query uses scalar sub-selects — single round-trip, no JOIN explosion
- State map reads from `fact_state_trends` (pre-aggregated), not `news_enriched`
- Cache key includes `(start_date, end_date)` tuple
- GeoJSON loaded once via `@st.cache_data` in `utils/geo.py`
- Limit bar chart to `LIMIT 10`; publishers table to `LIMIT 15`

### 12. Recommended File Structure

```
dashboard/
├── pages/overview.py
├── queries/overview.sql
└── components/charts.py          # draw_top_topics_bar, draw_category_donut, etc.
```

---

## 4. Dashboard 2 — Trending Topics

### 1. Business Objective

Track narrative velocity: which topic clusters are gaining momentum, how trend scores rank day-over-day, which stories are newly emerging, and how individual topics evolve over time. Answers: *"What stories are breaking? Which narratives are accelerating?"*

### 2. Required Tables

| Table | Role |
|-------|------|
| `fact_topic_trends` | Rankings, heatmaps, timelines, growth metrics |
| `fact_emerging_topics` | Emerging/radar panel with headlines and sources |
| `news_enriched` | Drill-down article list for selected topic |
| `topic_cluster` | Optional: cluster metadata on article drill-down |

### 3. SQL Queries

**Latest-day leaderboard:**

```sql
SELECT topic_cluster, article_count, avg_sentiment,
       growth_rate, trend_score, positive_count, negative_count, neutral_count
FROM fact_topic_trends
WHERE trend_date = :snapshot_date
ORDER BY trend_score DESC
LIMIT 25;
```

**14-day trend matrix (heatmap):**

```sql
SELECT trend_date, topic_cluster, article_count, trend_score
FROM fact_topic_trends
WHERE trend_date BETWEEN :start_date AND :end_date
  AND topic_cluster IN (
      SELECT topic_cluster FROM fact_topic_trends
      WHERE trend_date = :end_date
      ORDER BY trend_score DESC LIMIT 15
  )
ORDER BY trend_date, topic_cluster;
```

**Topic growth timeline (single topic):**

```sql
SELECT trend_date, article_count, growth_rate, trend_score, avg_sentiment
FROM fact_topic_trends
WHERE topic_cluster = :topic
  AND trend_date BETWEEN :start_date AND :end_date
ORDER BY trend_date;
```

**Emerging topics radar:**

```sql
SELECT detection_date, topic_cluster, article_count, baseline_avg,
       growth_rate, trend_score, status, sample_headline, top_keywords, top_sources
FROM fact_emerging_topics
WHERE detection_date BETWEEN :start_date AND :end_date
ORDER BY detection_date DESC, trend_score DESC
LIMIT 30;
```

**Article drill-down:**

```sql
SELECT article_id, title, source_name, published_at, sentiment_label, detected_state
FROM news_enriched
WHERE topic_cluster = :topic
  AND published_at::date BETWEEN :start_date AND :end_date
ORDER BY published_at DESC
LIMIT 50;
```

### 4. Python Data Transformations

```python
def build_heatmap_pivot(df: pd.DataFrame) -> pd.DataFrame:
    return df.pivot(index="topic_cluster", columns="trend_date", values="article_count").fillna(0)

def rank_topics_latest(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["rank"] = df["trend_score"].rank(ascending=False, method="dense").astype(int)
    df["sentiment_color"] = df["avg_sentiment"].apply(
        lambda x: "positive" if x > 0.1 else ("negative" if x < -0.1 else "neutral")
    )
    return df

def explode_emerging_sources(df: pd.DataFrame) -> pd.DataFrame:
    """Flatten top_sources JSONB for display."""
    rows = []
    for _, r in df.iterrows():
        sources = r["top_sources"] if isinstance(r["top_sources"], list) else []
        rows.append({**r.to_dict(), "top_source": sources[0] if sources else "—"})
    return pd.DataFrame(rows)
```

### 5. Plotly Visualizations

```python
def draw_trend_leaderboard(df):
    fig = px.bar(
        df.head(20), x="trend_score", y="topic_cluster", orientation="h",
        color="growth_rate", color_continuous_scale="RdYlGn",
        title="Trend Score Rankings",
        labels={"trend_score": "Trend Score", "growth_rate": "Growth %"},
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"})
    return apply_custom_theme(fig)

def draw_topic_heatmap(pivot_df):
    fig = px.imshow(
        pivot_df, labels=dict(x="Date", y="Topic", color="Articles"),
        title="Topic Volume Heatmap (Top 15)",
        color_continuous_scale="Teal",
    )
    return apply_custom_theme(fig)

def draw_topic_timeline(df, topic: str):
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Bar(x=df["trend_date"], y=df["article_count"], name="Volume"), secondary_y=False)
    fig.add_trace(go.Scatter(x=df["trend_date"], y=df["trend_score"], name="Trend Score", mode="lines+markers"), secondary_y=True)
    fig.update_layout(title=f"Timeline: {topic}")
    return apply_custom_theme(fig)

def draw_velocity_scatter(df):
    fig = px.scatter(
        df, x="growth_rate", y="article_count", size="trend_score",
        color="avg_sentiment", hover_name="topic_cluster",
        color_continuous_scale="RdYlGn",
        title="Growth Velocity vs Volume",
    )
    return apply_custom_theme(fig)
```

### 6. KPI Cards

```python
latest = df_leaderboard[df_leaderboard["trend_date"] == df_leaderboard["trend_date"].max()]
render_kpi_row([
    {"label": "Active Topics Today",  "value": f"{len(latest):,}"},
    {"label": "Top Trend Score",      "value": f"{latest['trend_score'].max():,.0f}",
     "delta": f"{latest.iloc[0]['topic_cluster'][:30]}…"},
    {"label": "Avg Growth Rate",      "value": f"{latest['growth_rate'].mean():.1f}%"},
    {"label": "Emerging Signals",     "value": f"{len(df_emerging[df_emerging['status']=='emerging']):,}"},
])
```

### 7. Streamlit Layout

```
┌──────────────────────────────────────────────────────────────────────────┐
│  🔥 Trending Topics                                                      │
├──────────────────────────────────────────────────────────────────────────┤
│  [KPI] [KPI] [KPI] [KPI]                                                 │
├──────────────────────────────────────────────────────────────────────────┤
│  Tabs: [Leaderboard] [Heatmap] [Emerging Radar] [Topic Deep-Dive]        │
├──────────────────────────────────────────────────────────────────────────┤
│  Tab content (charts + tables)                                           │
└──────────────────────────────────────────────────────────────────────────┘
```

```python
tab_lb, tab_hm, tab_em, tab_dd = st.tabs(["Leaderboard", "Heatmap", "Emerging", "Deep-Dive"])

with tab_lb:
    st.plotly_chart(draw_trend_leaderboard(df_lb), use_container_width=True)
    st.plotly_chart(draw_velocity_scatter(df_lb), use_container_width=True)

with tab_hm:
    st.plotly_chart(draw_topic_heatmap(pivot), use_container_width=True)

with tab_em:
    st.dataframe(df_emerging, use_container_width=True)

with tab_dd:
    topic = st.selectbox("Topic", options=topic_list,
                         index=topic_list.index(st.session_state.selected_topic)
                         if st.session_state.selected_topic in topic_list else 0)
    st.plotly_chart(draw_topic_timeline(df_timeline, topic), use_container_width=True)
    st.dataframe(df_articles, use_container_width=True)
```

### 8. Filters

| Filter | Widget | SQL param |
|--------|--------|-----------|
| Date range | Sidebar date input | `:start_date`, `:end_date`, `:snapshot_date` (= end) |
| Min trend score | Slider | `HAVING trend_score >= :min_score` |
| Sentiment band | Multiselect | Filter leaderboard in Pandas post-query |
| Status (emerging tab) | Selectbox | `status = :status` |

### 9. Drill-Down Navigation

| From | To | Mechanism |
|------|-----|-----------|
| Overview topic bar | This page, Deep-Dive tab | `selected_topic` pre-fills selectbox |
| Leaderboard row click | Deep-Dive tab | Set `selected_topic`, rerun |
| Emerging headline click | Deep-Dive tab | `selected_topic = row.topic_cluster` |
| Article table row | External URL (future) | Join `clean_news.url` if added |

### 10. User Interactions

- Tab persistence via `st.session_state.active_tab`
- Topic selectbox syncs with cross-page `selected_topic`
- Leaderboard table sortable via `st.dataframe` column config
- Download emerging topics as CSV (`st.download_button`)

### 11. Performance Considerations

- Heatmap sub-query limits to top 15 topics by latest `trend_score` — avoids N×M matrix blow-up
- Uses index `idx_ftt_topic_date` and `idx_ftt_date_count`
- Article drill-down capped at `LIMIT 50`
- Separate cache keys per tab to avoid loading all data on every tab switch

### 12. Recommended File Structure

```
dashboard/
├── pages/trending_topics.py
├── queries/trending_topics.sql
└── components/charts.py          # heatmap, scatter, timeline builders
```

---

## 5. Dashboard 3 — Category Analysis

### 1. Business Objective

Reveal how editorial attention distributes across domains (politics, sports, business, technology, entertainment, etc.), which categories are growing or declining, and how source diversity varies by category. Answers: *"Where is media focus concentrated? Which beats are heating up?"*

### 2. Required Tables

| Table | Role |
|-------|------|
| `fact_category_trends` | All time-series, rankings, growth |
| `news_enriched` | Optional drill-down articles by category |

### 3. SQL Queries

**Category time-series:**

```sql
SELECT trend_date, category, article_count, source_count,
       avg_sentiment, growth_rate, prev_day_count
FROM fact_category_trends
WHERE trend_date BETWEEN :start_date AND :end_date
ORDER BY trend_date, category;
```

**Latest-day rankings:**

```sql
SELECT category, article_count, source_count, avg_sentiment, growth_rate,
       RANK() OVER (ORDER BY article_count DESC) AS volume_rank,
       RANK() OVER (ORDER BY growth_rate DESC NULLS LAST) AS growth_rank
FROM fact_category_trends
WHERE trend_date = :snapshot_date
ORDER BY article_count DESC;
```

**Category share (snapshot):**

```sql
SELECT category, article_count,
       ROUND(100.0 * article_count / SUM(article_count) OVER (), 1) AS share_pct
FROM fact_category_trends
WHERE trend_date = :snapshot_date
ORDER BY article_count DESC;
```

**Historical dominance (stacked area):**

```sql
SELECT trend_date, category, article_count
FROM fact_category_trends
WHERE trend_date BETWEEN :start_date AND :end_date
ORDER BY trend_date;
```

### 4. Python Data Transformations

```python
def apply_rolling_average(df: pd.DataFrame, group_col: str, value_col: str, window: int = 7) -> pd.DataFrame:
    df = df.sort_values([group_col, "trend_date"])
    df[f"rolling_{window}d"] = df.groupby(group_col)[value_col].transform(
        lambda x: x.rolling(window, min_periods=1).mean()
    )
    return df

def filter_categories(df: pd.DataFrame, selected: list[str]) -> pd.DataFrame:
    if selected:
        return df[df["category"].isin(selected)]
    return df

def compute_category_momentum(df: pd.DataFrame) -> pd.DataFrame:
    """Compare last 7 days vs prior 7 days per category."""
    latest = df["trend_date"].max()
    recent = df[df["trend_date"] > latest - pd.Timedelta(days=7)]
    prior  = df[(df["trend_date"] <= latest - pd.Timedelta(days=7)) &
                (df["trend_date"] > latest - pd.Timedelta(days=14))]
    r = recent.groupby("category")["article_count"].sum()
    p = prior.groupby("category")["article_count"].sum()
    momentum = ((r - p) / p.replace(0, 1) * 100).reset_index(name="momentum_pct")
    return momentum.sort_values("momentum_pct", ascending=False)
```

### 5. Plotly Visualizations

```python
def draw_stacked_area(df):
    fig = px.area(
        df, x="trend_date", y="article_count", color="category",
        title="Category Volume Over Time (Stacked)",
        groupnorm="",  # raw counts, not normalised
    )
    return apply_custom_theme(fig)

def draw_category_donut_rankings(df):
    fig = px.pie(df, values="share_pct", names="category", hole=0.4,
                 title="Category Share (Latest Day)")
    return apply_custom_theme(fig)

def draw_category_trend_lines(df):
    fig = px.line(
        df, x="trend_date", y="rolling_7d", color="category",
        title="7-Day Rolling Average by Category",
    )
    return apply_custom_theme(fig)

def draw_category_ranking_bar(df):
    fig = px.bar(
        df, x="volume_rank", y="category", orientation="h",
        color="growth_rate", color_continuous_scale="RdYlGn",
        title="Category Rankings (Volume vs Growth)",
        hover_data=["article_count", "source_count", "avg_sentiment"],
    )
    return apply_custom_theme(fig)
```

### 6. KPI Cards

```python
snap = df_rank[df_rank["trend_date"] == end_date]
top3 = snap.nlargest(3, "article_count")
render_kpi_row([
    {"label": top3.iloc[i]["category"].title(), "value": f"{top3.iloc[i]['article_count']:,}",
     "delta": f"{top3.iloc[i]['growth_rate']:.1f}% DoD"}
    for i in range(min(3, len(top3)))
] + [{"label": "Categories Tracked", "value": f"{snap['category'].nunique()}"}])
```

### 7. Streamlit Layout

```
┌──────────────────────────────────────────────────────────────────────────┐
│  📂 Category Analysis                                                    │
├──────────────────────────────────────────────────────────────────────────┤
│  [KPI top-3 categories] [KPI total categories]                         │
├──────────────────────────────────────────────────────────────────────────┤
│  Stacked Area Chart (full width)                                       │
├───────────────────────────────┬──────────────────────────────────────────┤
│  Donut Share (col 40%)        │  Trend Lines 7d MA (col 60%)             │
├──────────────────────────────────────────────────────────────────────────┤
│  Rankings Table + Momentum Bar                                           │
└──────────────────────────────────────────────────────────────────────────┘
```

### 8. Filters

| Filter | Widget | Effect |
|--------|--------|--------|
| Date range | Sidebar | All queries |
| Category multiselect | Checkbox group | Pandas filter post-query (keeps cache key stable) |
| Normalise stacked area | Toggle | Switch to `groupnorm='fraction'` for 100% stacked |
| Min source count | Slider | Filter categories with low publisher diversity |

### 9. Drill-Down Navigation

| From | To | State key |
|------|-----|-----------|
| Category click in donut | Filter Trending Topics by articles in category | `selected_category` → redirect to overview or filter `news_enriched` |
| Ranking row | Publisher Analysis filtered by `top_category` | `selected_category` |
| Overview donut | This page | `selected_category` pre-selected |

### 10. User Interactions

- Toggle between absolute and normalised stacked area
- Category checkbox group instantly filters all charts (Pandas, no re-query)
- Rankings table with conditional formatting on `growth_rate`
- Export rankings CSV

### 11. Performance Considerations

- `fact_category_trends` is small (categories × days) — safe to load full range
- Index `idx_fct_category_date` supports time-series
- Rolling average computed in Pandas, not SQL window functions (simpler, cacheable)
- Category multiselect applied in Python to reuse one cached query

### 12. Recommended File Structure

```
dashboard/
├── pages/category_analysis.py
├── queries/category_analysis.sql
└── utils/transforms.py             # rolling avg, momentum helpers
```

---

## 6. Dashboard 4 — State Analysis

### 1. Business Objective

Map geographic news density across Indian states, identify fastest-growing regions, surface dominant topics per state, and expose category mix via `category_breakdown` JSONB. Answers: *"Where is news happening? Which states are seeing surges?"*

### 2. Required Tables

| Table | Role |
|-------|------|
| `fact_state_trends` | Map, rankings, growth, category breakdown |
| `news_enriched` | Article drill-down by state |
| `fact_topic_trends` | Cross-filter top topics for selected state |

### 3. SQL Queries

**State totals for map:**

```sql
SELECT state_name, SUM(article_count) AS article_count,
       ROUND(AVG(avg_sentiment)::numeric, 3) AS avg_sentiment
FROM fact_state_trends
WHERE trend_date BETWEEN :start_date AND :end_date
GROUP BY state_name;
```

**State rankings (latest day):**

```sql
SELECT state_name, article_count, growth_rate, avg_sentiment, top_topic, category_breakdown
FROM fact_state_trends
WHERE trend_date = :snapshot_date
ORDER BY article_count DESC;
```

**State growth time-series:**

```sql
SELECT trend_date, state_name, article_count, growth_rate
FROM fact_state_trends
WHERE state_name = :state
  AND trend_date BETWEEN :start_date AND :end_date
ORDER BY trend_date;
```

**Top topics by state (from enriched, for drill-down):**

```sql
SELECT topic_cluster, COUNT(*) AS article_count
FROM news_enriched
WHERE detected_state = :state
  AND topic_cluster IS NOT NULL
  AND published_at::date BETWEEN :start_date AND :end_date
GROUP BY topic_cluster
ORDER BY article_count DESC
LIMIT 10;
```

**Regional aggregate:**

```sql
SELECT trend_date,
       CASE
           WHEN state_name IN ('Jammu and Kashmir','Himachal Pradesh','Punjab','Uttarakhand',
               'Haryana','Delhi','Rajasthan','Uttar Pradesh','Chandigarh') THEN 'North'
           WHEN state_name IN ('Bihar','Jharkhand','Odisha','West Bengal','Sikkim') THEN 'East'
           WHEN state_name IN ('Assam','Arunachal Pradesh','Manipur','Meghalaya','Mizoram',
               'Nagaland','Tripura') THEN 'North-East'
           WHEN state_name IN ('Maharashtra','Gujarat','Goa','Madhya Pradesh','Chhattisgarh') THEN 'West'
           WHEN state_name IN ('Karnataka','Kerala','Tamil Nadu','Andhra Pradesh','Telangana',
               'Puducherry','Lakshadweep','Andaman and Nicobar Islands') THEN 'South'
           ELSE 'Other'
       END AS region,
       SUM(article_count) AS article_count
FROM fact_state_trends
WHERE trend_date BETWEEN :start_date AND :end_date
GROUP BY trend_date, region
ORDER BY trend_date;
```

### 4. Python Data Transformations

```python
# utils/geo.py

STATE_NAME_MAP = {
    # Normalise warehouse names → GeoJSON ST_NM keys
    "NCT of Delhi": "NCT of Delhi",
    "Delhi": "NCT of Delhi",
    "Jammu & Kashmir": "Jammu & Kashmir",
    "Andaman and Nicobar": "Andaman & Nicobar Islands",
    # … extend as ingestion normalisation evolves
}

def normalise_state_names(df: pd.DataFrame, col: str = "state_name") -> pd.DataFrame:
    df = df.copy()
    df[col] = df[col].replace(STATE_NAME_MAP)
    return df

def parse_category_breakdown(df: pd.DataFrame) -> pd.DataFrame:
    """Expand JSONB category_breakdown into a long-format DataFrame for stacked bars."""
    records = []
    for _, row in df.iterrows():
        breakdown = row["category_breakdown"] or {}
        if isinstance(breakdown, str):
            breakdown = json.loads(breakdown)
        for cat, count in breakdown.items():
            records.append({"state_name": row["state_name"], "category": cat, "count": count})
    return pd.DataFrame(records)
```

### 5. Plotly Visualizations

```python
@st.cache_data(ttl=86400)
def load_india_geojson() -> dict:
    url = "https://raw.githubusercontent.com/abhijithganesh/Indian-States-GeoJSON/master/indian_states.geojson"
    with urllib.request.urlopen(url, timeout=10) as resp:
        return json.loads(resp.read().decode())

def draw_india_choropleth(df, geojson):
    fig = px.choropleth(
        df, geojson=geojson, locations="state_name",
        featureidkey="properties.NAME_1",  # verify against chosen GeoJSON
        color="article_count", color_continuous_scale="Tealgrn",
        title="India News Coverage by State",
        hover_data=["avg_sentiment"],
    )
    fig.update_geos(fitbounds="locations", visible=False)
    return apply_custom_theme(fig)

def draw_state_heatmap(df_pivot):
    """States × dates article count matrix."""
    fig = px.imshow(df_pivot, labels=dict(color="Articles"), color_continuous_scale="Teal")
    fig.update_layout(title="State Volume Heatmap")
    return apply_custom_theme(fig)

def draw_state_trend_line(df, state: str):
    fig = px.line(df, x="trend_date", y="article_count", title=f"{state} — Volume Trend")
    return apply_custom_theme(fig)

def draw_state_category_stack(df_long, state: str):
    sub = df_long[df_long["state_name"] == state]
    fig = px.bar(sub, x="category", y="count", title=f"{state} — Category Mix")
    return apply_custom_theme(fig)
```

### 6. KPI Cards

```python
ranked = df_rank.sort_values("article_count", ascending=False)
growth = df_rank.sort_values("growth_rate", ascending=False, na_position="last")
sent   = df_rank.sort_values("avg_sentiment", ascending=False, na_position="last")

render_kpi_row([
    {"label": "Highest Coverage", "value": ranked.iloc[0]["state_name"],
     "delta": f"{ranked.iloc[0]['article_count']:,} articles"},
    {"label": "Fastest Growing",  "value": growth.iloc[0]["state_name"],
     "delta": f"{growth.iloc[0]['growth_rate']:.1f}%"},
    {"label": "Top Topic (Leader)", "value": ranked.iloc[0]["top_topic"] or "—"},
    {"label": "States Active",    "value": f"{len(ranked):,}"},
])
```

### 7. Streamlit Layout

```
┌──────────────────────────────────────────────────────────────────────────┐
│  🗺️ State Analysis                                                       │
├──────────────────────────────────────────────────────────────────────────┤
│  [KPI] [KPI] [KPI] [KPI]                                                 │
├───────────────────────────────┬──────────────────────────────────────────┤
│  India Choropleth (col 60%)   │  Rankings Table (col 40%)                │
├───────────────────────────────┴──────────────────────────────────────────┤
│  State selector → Trend Line + Category Mix + Top Topics                 │
└──────────────────────────────────────────────────────────────────────────┘
```

### 8. Filters

| Filter | Widget | Effect |
|--------|--------|--------|
| Date range | Sidebar | All queries |
| Region | Selectbox (North/South/East/West/NE) | Filters map + table |
| State | Selectbox | Deep-dive panel |
| Min articles | Slider | Hides low-volume states on map |

### 9. Drill-Down Navigation

| From | To | State key |
|------|-----|-----------|
| Overview choropleth click | This page, state pre-selected | `selected_state` |
| Rankings row | State deep-dive panel | `selected_state` |
| Top topic in state panel | Trending Topics | `selected_topic` |

### 10. User Interactions

- Choropleth click → update `selected_state` (via Plotly `selectedData` + `st.plotly_events` optional)
- Region filter highlights subset on map
- Rankings table sortable; click row to load deep-dive
- Category breakdown bar appears on state selection

### 11. Performance Considerations

- GeoJSON cached 24h (`ttl=86400`)
- State name normalisation prevents empty map joins
- Map query uses `fact_state_trends` aggregation, not `news_enriched` GROUP BY
- Index `idx_fst_state_date` for single-state time-series
- Regional CASE expression computed in SQL to avoid Python region dict maintenance in hot path

### 12. Recommended File Structure

```
dashboard/
├── pages/state_analysis.py
├── queries/state_analysis.sql
└── utils/geo.py                    # GeoJSON + STATE_NAME_MAP
```

---

## 7. Dashboard 5 — Publisher Analysis

### 1. Business Objective

Analyse publisher market share, editorial diversity (category count), sentiment profile, topic ownership, and coverage trends over time. Answers: *"Who dominates coverage? Are sources specialised or generalist? How is publisher output trending?"*

### 2. Required Tables

| Table | Role |
|-------|------|
| `fact_source_coverage` | Rankings, treemap, trend lines |
| `news_enriched` | Topic ownership drill-down |
| `fact_topic_trends` | Cross-reference top topics per source |

### 3. SQL Queries

**Publisher rankings (period aggregate):**

```sql
SELECT source_name,
       SUM(article_count) AS article_count,
       ROUND(AVG(category_count)::numeric, 1) AS avg_category_breadth,
       ROUND(AVG(avg_sentiment)::numeric, 3) AS avg_sentiment,
       MODE() WITHIN GROUP (ORDER BY top_category) AS dominant_category,
       MODE() WITHIN GROUP (ORDER BY top_topic) AS dominant_topic
FROM fact_source_coverage
WHERE coverage_date BETWEEN :start_date AND :end_date
GROUP BY source_name
ORDER BY article_count DESC;
```

**Coverage share (treemap):**

```sql
SELECT source_name, SUM(article_count) AS article_count,
       ROUND(AVG(avg_sentiment)::numeric, 3) AS avg_sentiment
FROM fact_source_coverage
WHERE coverage_date BETWEEN :start_date AND :end_date
GROUP BY source_name
ORDER BY article_count DESC
LIMIT 30;
```

**Publisher trend lines:**

```sql
SELECT coverage_date, source_name, article_count, category_count, avg_sentiment
FROM fact_source_coverage
WHERE source_name = ANY(:sources)
  AND coverage_date BETWEEN :start_date AND :end_date
ORDER BY coverage_date, source_name;
```

**Topic ownership matrix:**

```sql
SELECT source_name, topic_cluster, COUNT(*) AS article_count
FROM news_enriched
WHERE published_at::date BETWEEN :start_date AND :end_date
  AND topic_cluster IS NOT NULL
GROUP BY source_name, topic_cluster
ORDER BY article_count DESC;
```

**Coverage distribution (daily ecosystem total vs top-N share):**

```sql
WITH daily AS (
    SELECT coverage_date, SUM(article_count) AS ecosystem_total
    FROM fact_source_coverage
    WHERE coverage_date BETWEEN :start_date AND :end_date
    GROUP BY coverage_date
),
top5 AS (
    SELECT coverage_date, SUM(article_count) AS top5_total
    FROM (
        SELECT coverage_date, source_name, article_count,
               RANK() OVER (PARTITION BY coverage_date ORDER BY article_count DESC) AS rnk
        FROM fact_source_coverage
        WHERE coverage_date BETWEEN :start_date AND :end_date
    ) sub WHERE rnk <= 5
    GROUP BY coverage_date
)
SELECT d.coverage_date, d.ecosystem_total, t.top5_total,
       ROUND(100.0 * t.top5_total / NULLIF(d.ecosystem_total, 0), 1) AS top5_share_pct
FROM daily d JOIN top5 t ON d.coverage_date = t.coverage_date
ORDER BY d.coverage_date;
```

### 4. Python Data Transformations

```python
def compute_publisher_share(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    total = df["article_count"].sum()
    df["share_pct"] = (df["article_count"] / total * 100).round(2) if total else 0
    return df.sort_values("article_count", ascending=False)

def build_topic_ownership_pivot(df: pd.DataFrame, top_n_sources: int = 10) -> pd.DataFrame:
    top_sources = df.groupby("source_name")["article_count"].sum().nlargest(top_n_sources).index
    sub = df[df["source_name"].isin(top_sources)]
    return sub.pivot_table(index="topic_cluster", columns="source_name",
                           values="article_count", aggfunc="sum", fill_value=0)

def classify_publisher_type(row) -> str:
    if row["avg_category_breadth"] >= 5:
        return "Generalist"
    if row["avg_category_breadth"] <= 2:
        return "Specialist"
    return "Mixed"
```

### 5. Plotly Visualizations

```python
def draw_publisher_treemap(df):
    fig = px.treemap(
        df, path=["source_name"], values="article_count",
        color="avg_sentiment", color_continuous_scale="RdBu",
        title="Publisher Coverage Share & Sentiment",
    )
    return apply_custom_theme(fig)

def draw_publisher_bar(df):
    fig = px.bar(
        df.head(20), x="article_count", y="source_name", orientation="h",
        color="share_pct", color_continuous_scale="Teal",
        title="Publisher Rankings",
        hover_data=["dominant_category", "dominant_topic", "avg_sentiment"],
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"})
    return apply_custom_theme(fig)

def draw_source_trend_lines(df):
    fig = px.line(
        df, x="coverage_date", y="article_count", color="source_name",
        title="Publisher Output Over Time",
    )
    return apply_custom_theme(fig)

def draw_concentration_line(df):
    fig = px.line(
        df, x="coverage_date", y="top5_share_pct",
        title="Top-5 Publisher Concentration (% of ecosystem)",
    )
    fig.update_layout(yaxis=dict(range=[0, 100]))
    return apply_custom_theme(fig)

def draw_topic_ownership_heatmap(pivot_df):
    fig = px.imshow(pivot_df, labels=dict(color="Articles"), color_continuous_scale="Teal")
    fig.update_layout(title="Topic Ownership Matrix (Top Publishers)")
    return apply_custom_theme(fig)
```

### 6. KPI Cards

```python
stats = compute_publisher_share(df_pub)
render_kpi_row([
    {"label": "Top Publisher", "value": stats.iloc[0]["source_name"],
     "delta": f"{stats.iloc[0]['share_pct']:.1f}% share"},
    {"label": "Active Sources", "value": f"{len(stats):,}"},
    {"label": "Top-5 Concentration", "value": f"{conc_df['top5_share_pct'].iloc[-1]:.1f}%"},
    {"label": "Ecosystem Sentiment", "value": f"{stats['avg_sentiment'].mean():.2f}"},
])
```

### 7. Streamlit Layout

```
┌──────────────────────────────────────────────────────────────────────────┐
│  📰 Publisher Analysis                                                   │
├──────────────────────────────────────────────────────────────────────────┤
│  [KPI] [KPI] [KPI] [KPI]                                                 │
├──────────────────────────────────────────────────────────────────────────┤
│  Treemap (full width)                                                    │
├───────────────────────────────┬──────────────────────────────────────────┤
│  Rankings Bar (col 50%)       │  Concentration Trend (col 50%)           │
├──────────────────────────────────────────────────────────────────────────┤
│  Multi-select sources → Trend Lines                                      │
├──────────────────────────────────────────────────────────────────────────┤
│  Topic Ownership Heatmap                                                 │
└──────────────────────────────────────────────────────────────────────────┘
```

### 8. Filters

| Filter | Widget | Effect |
|--------|--------|--------|
| Date range | Sidebar | All queries |
| Publisher multiselect | Multiselect (default top 5) | Trend line chart |
| Min articles | Slider | Filters rankings |
| Publisher type | Selectbox (All/Generalist/Specialist) | Pandas filter |

### 9. Drill-Down Navigation

| From | To | State key |
|------|-----|-----------|
| Overview publisher table | This page | `selected_source` |
| Treemap click | Trend lines for that source | `selected_source` |
| Dominant topic hover | Trending Topics | `selected_topic` |

### 10. User Interactions

- Treemap click selects publisher for trend panel
- Multiselect syncs with `selected_source` from other pages
- Rankings table exportable
- Toggle linear/log scale on concentration chart

### 11. Performance Considerations

- Treemap limited to top 30 publishers
- Topic ownership pivot restricted to top 10 sources × top 20 topics
- Index `idx_fsc_source_date` for trend lines
- `MODE() WITHIN GROUP` computed in SQL, not Python
- Topic ownership query is heaviest — cache separately with longer TTL (2h)

### 12. Recommended File Structure

```
dashboard/
├── pages/publisher_analysis.py
├── queries/publisher_analysis.sql
└── components/charts.py          # treemap, concentration line
```

---

## 8. Dashboard 6 — AI Analytics

### 1. Business Objective

Enable non-technical users to ask natural-language questions about the news warehouse and receive validated SQL results, auto-generated visualisations, and executive narrative insights. Answers ad hoc questions like: *"Which states had negative sentiment on politics this week?"* or *"Show emerging topics covered by The Hindu."*

### 2. Required Tables

All warehouse tables (read-only):

| Table | AI use |
|-------|--------|
| `news_enriched` | Article-level ad hoc queries |
| `fact_topic_trends` | Trend and ranking questions |
| `fact_category_trends` | Category comparisons |
| `fact_state_trends` | Geographic questions |
| `fact_source_coverage` | Publisher questions |
| `fact_entity_mentions` | Entity/person/org spotlight |
| `fact_emerging_topics` | Breaking story questions |
| `topic_cluster` | Cluster membership lookups |

### 3. SQL Queries

AI-generated — not pre-built. The schema context file documents available tables:

```python
# genai/schema_context.py
WAREHOUSE_SCHEMA = """
TABLE news_enriched (
  article_id TEXT PK, title TEXT, category TEXT, source_name TEXT,
  published_at TIMESTAMPTZ, detected_state TEXT, detected_city TEXT,
  topic_cluster TEXT, sentiment_label TEXT, sentiment_score NUMERIC
)
TABLE fact_topic_trends (
  trend_date DATE, topic_cluster TEXT, article_count INT,
  avg_sentiment NUMERIC, growth_rate NUMERIC, trend_score NUMERIC
)
-- … full definitions for all 8 tables
"""
```

**Example generated queries (for testing):**

```sql
-- "Top 5 emerging topics this week"
SELECT topic_cluster, article_count, growth_rate, sample_headline
FROM fact_emerging_topics
WHERE detection_date >= CURRENT_DATE - INTERVAL '7 days'
  AND status = 'emerging'
ORDER BY trend_score DESC
LIMIT 5;

-- "Category breakdown in Maharashtra"
SELECT category, SUM(article_count) AS articles
FROM fact_category_trends fct
WHERE trend_date >= CURRENT_DATE - INTERVAL '30 days'
  AND category IN (
      SELECT key FROM fact_state_trends fst,
      LATERAL jsonb_each_text(fst.category_breakdown) AS kv(key, val)
      WHERE fst.state_name ILIKE 'Maharashtra'
        AND fst.trend_date = (SELECT MAX(trend_date) FROM fact_state_trends)
  )
GROUP BY category ORDER BY articles DESC LIMIT 10;
```

### 4. Python Data Transformations

```python
# genai/query_executor.py

MAX_ROWS = 500
QUERY_TIMEOUT_SEC = 30

def post_process_results(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise types for chart generator."""
    for col in df.columns:
        if "date" in col.lower():
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df.head(MAX_ROWS)

def enforce_limit(sql: str, max_rows: int = 20) -> str:
    if "limit" not in sql.lower():
        sql = sql.rstrip(";") + f" LIMIT {max_rows}"
    return sql
```

### 5. Plotly Visualizations

Auto-selected by `genai/chart_generator.py`:

| DataFrame shape | Chart type |
|-----------------|------------|
| Date + numeric | `px.line` (multi-series if categorical col present) |
| Categorical + numeric | `px.bar` horizontal, top 15 rows |
| 2+ numeric, no date | `px.scatter` |
| Single numeric column | `px.histogram` |
| 3+ categories, hierarchical | `px.treemap` |
| Lat/lon or state names | `px.choropleth` (if state column detected) |
| Empty or 1 column | No chart — table only |

```python
def generate_auto_chart(df: pd.DataFrame, question: str) -> go.Figure | None:
    if df.empty or len(df.columns) < 2:
        return None
    cols = df.columns.tolist()
    date_col = next((c for c in cols if "date" in c.lower() or pd.api.types.is_datetime64_any_dtype(df[c])), None)
    num_cols = df.select_dtypes(include="number").columns.tolist()
    cat_cols = [c for c in cols if c not in num_cols]

    if date_col and num_cols:
        fig = px.line(df, x=date_col, y=num_cols[0],
                      color=cat_cols[0] if cat_cols else None,
                      title=f"Trend: {question[:60]}")
    elif cat_cols and num_cols:
        fig = px.bar(df.head(15), x=num_cols[0], y=cat_cols[0], orientation="h",
                     title=f"Ranking: {question[:60]}")
    elif len(num_cols) >= 2:
        fig = px.scatter(df, x=num_cols[0], y=num_cols[1], title="Correlation View")
    else:
        return None
    return apply_custom_theme(fig)
```

### 6. KPI Cards

Not primary UI — optional summary row when query returns aggregate scalars:

```python
if len(df) == 1 and len(df.columns) <= 4:
    render_kpi_row([{"label": c, "value": str(df[c].iloc[0])} for c in df.columns])
```

### 7. Streamlit Layout

```
┌──────────────────────────────────────────────────────────────────────────┐
│  🤖 AI Analytics                                                         │
├───────────────────────────────┬──────────────────────────────────────────┤
│  Chat History (col 35%)       │  Results Panel (col 65%)                 │
│  ┌─────────────────────────┐  │  Tabs: [Chart] [Data] [Insights] [SQL]   │
│  │ User: …                 │  │  ┌────────────────────────────────────┐  │
│  │ AI: …                   │  │  │  Plotly chart / table / narrative  │  │
│  │ …                       │  │  └────────────────────────────────────┘  │
│  └─────────────────────────┘  │                                          │
├───────────────────────────────┴──────────────────────────────────────────┤
│  st.chat_input("Ask about Indian news data…")                            │
└──────────────────────────────────────────────────────────────────────────┘
```

```python
# pages/ai_analytics.py
import streamlit as st
from genai.text_to_sql import generate_sql
from genai.sql_validator import validate_sql_safety
from genai.query_executor import execute_safe_query
from genai.chart_generator import generate_auto_chart
from genai.insight_generator import generate_insights

st.set_page_config(page_title="AI Analytics", layout="wide")

for msg in st.session_state.ai_chat_history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("Ask a question about the news warehouse"):
    st.session_state.ai_chat_history.append({"role": "user", "content": prompt})

    sql = generate_sql(prompt)
    if not validate_sql_safety(sql):
        st.error("Generated SQL failed safety validation.")
        st.stop()

    with st.spinner("Querying warehouse…"):
        df = execute_safe_query(sql)

  chart = generate_auto_chart(df, prompt)
    insights = generate_insights(df, prompt)

    tab_chart, tab_data, tab_insight, tab_sql = st.tabs(["Chart", "Data", "Insights", "SQL"])
    with tab_chart:
        if chart:
            st.plotly_chart(chart, use_container_width=True)
        else:
            st.info("No chart auto-selected for this result shape.")
    with tab_data:
        st.dataframe(df, use_container_width=True)
    with tab_insight:
        st.markdown(insights)
    with tab_sql:
        st.code(sql, language="sql")

    st.session_state.ai_chat_history.append({"role": "assistant", "content": insights})
```

### 8. Filters

| Control | Purpose |
|---------|---------|
| Example questions | `st.sidebar.selectbox` populates chat input |
| Row limit override | Sidebar slider (max 500) passed to executor |
| Include chart toggle | Skip chart generation for table-only intent |
| Clear chat | Resets `ai_chat_history` |

### 9. Drill-Down Navigation

| From | To | Mechanism |
|------|-----|-----------|
| AI result with `topic_cluster` column | Trending Topics | "Explore topic" button sets `selected_topic` |
| AI result with `state_name` | State Analysis | "View on map" button |
| Suggested follow-ups | Same page | Gemini generates 2–3 follow-up chips |

### 10. User Interactions

- `st.chat_input` conversational loop
- SQL visible in dedicated tab (transparency / audit)
- Copy SQL button
- Download results CSV
- Regenerate chart with alternate type (bar vs line) via selectbox
- Error recovery: if SQL fails, show error + "Rephrase" suggestion from Gemini

### 11. Performance Considerations

- **Read-only DB user** — `news_analytics_reader` with `SELECT` on warehouse schema only
- **Statement timeout** — `SET statement_timeout = '30s'` per AI query session
- **LIMIT enforcement** — append `LIMIT 20` if missing; cap at 500
- **No cache on AI queries** — results are ad hoc; cache only schema context
- **Rate limiting** — max 10 Gemini calls per session minute via `st.session_state.api_call_count`
- **Async optional** — chart + insights can run in parallel with `concurrent.futures` if latency > 3s

### 12. Recommended File Structure

```
genai/
├── schema_context.py       # Table DDL strings for LLM
├── text_to_sql.py          # generate_sql(question) → str
├── sql_validator.py        # validate_sql_safety(sql) → bool
├── query_executor.py       # execute_safe_query(sql) → DataFrame
├── chart_generator.py      # generate_auto_chart(df, question) → Figure
└── insight_generator.py    # generate_insights(df, question) → str

dashboard/
├── pages/ai_analytics.py
└── utils/gemini_client.py  # Thin wrapper: configure API key from config
```

### AI Layer Implementation Detail

**Text-to-SQL (`genai/text_to_sql.py`):**

```python
import google.generativeai as genai
from genai.schema_context import WAREHOUSE_SCHEMA

SYSTEM_PROMPT = f"""You are a PostgreSQL expert for an Indian news analytics warehouse.
{WAREHOUSE_SCHEMA}

Rules:
1. Return ONLY a valid PostgreSQL SELECT statement. No markdown, no explanation.
2. Never use INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE, CREATE, GRANT.
3. Use ILIKE for fuzzy state/source name matching.
4. Default LIMIT 20 for list queries.
5. Prefer fact_* tables over news_enriched for aggregations.
6. Dates are in Asia/Kolkata context; use published_at::date or trend_date as appropriate.
"""

def generate_sql(question: str, history: list | None = None) -> str:
    model = genai.GenerativeModel("gemini-2.0-flash")
    response = model.generate_content([SYSTEM_PROMPT, question])
    return response.text.strip().strip("`").removeprefix("sql").strip()
```

**SQL Validator (`genai/sql_validator.py`):**

```python
import re

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|truncate|create|grant|revoke|"
    r"replace|merge|call|execute|copy|pg_sleep|pg_read_file)\b",
    re.IGNORECASE,
)

def validate_sql_safety(sql: str) -> bool:
    clean = sql.strip().rstrip(";")
    if not clean.lower().startswith("select"):
        return False
    if FORBIDDEN.search(clean):
        return False
    if ";" in clean:          # block multi-statement
        return False
    return True
```

**Add to `config.py`:**

```python
class APISettings(BaseSettings):
    # … existing keys …
    gemini_key: str = Field("", alias="GEMINI_API_KEY")
```

**Add to `requirements.txt`:**

```
google-generativeai>=0.8.0
```

---

## 9. Cross-Dashboard Navigation

### 9.1 Session State Contract

| Key | Type | Set by | Consumed by |
|-----|------|--------|-------------|
| `date_range` | `tuple[date, date]` | Any page sidebar | All pages |
| `selected_topic` | `str \| None` | Overview, Trending, AI | Trending Deep-Dive |
| `selected_category` | `str \| None` | Overview, Category | Category filters |
| `selected_state` | `str \| None` | Overview, State, AI | State deep-dive |
| `selected_source` | `str \| None` | Overview, Publisher, AI | Publisher trends |
| `ai_chat_history` | `list[dict]` | AI Analytics | AI Analytics |

### 9.2 Navigation Diagram

```mermaid
flowchart LR
    OV[Executive Overview]
    TT[Trending Topics]
    CA[Category Analysis]
    SA[State Analysis]
    PA[Publisher Analysis]
    AI[AI Analytics]

    OV -->|topic click| TT
    OV -->|state click| SA
    OV -->|publisher click| PA
    OV -->|category click| CA
    TT -->|topic timeline| TT
    SA -->|top topic| TT
    PA -->|dominant topic| TT
    AI -->|result drill-down| TT
    AI -->|result drill-down| SA
    CA -->|category filter| OV
```

### 9.3 Navigation Component (`components/navigation.py`)

```python
import streamlit as st

PAGES = {
    "Executive Overview": "pages/overview.py",
    "Trending Topics":    "pages/trending_topics.py",
    "Category Analysis":  "pages/category_analysis.py",
    "State Analysis":     "pages/state_analysis.py",
    "Publisher Analysis": "pages/publisher_analysis.py",
    "AI Analytics":       "pages/ai_analytics.py",
}

def render_sidebar_branding():
    st.sidebar.image("assets/logo.png", width=180)  # optional
    st.sidebar.title("News Intelligence")
    st.sidebar.caption("Warehouse analytics · Gemini AI")
    if st.sidebar.button("🔄 Refresh Data"):
        from utils.db import clear_query_cache
        clear_query_cache()
        st.rerun()

def drill_down(label: str, state_key: str, value: str, target_page: str):
    if st.button(f"→ {label}", key=f"drill_{state_key}_{value}"):
        st.session_state[state_key] = value
        st.switch_page(target_page)
```

---

## 10. Platform Performance & Security

### 10.1 Caching Strategy

| Layer | TTL | Scope |
|-------|-----|-------|
| `run_query()` | 3600s | All pre-built dashboard SQL |
| `load_india_geojson()` | 86400s | GeoJSON asset |
| `get_date_bounds()` | 3600s | Min/max published_at |
| AI queries | None | Ad hoc — never cached |
| `get_db_manager()` | ∞ | `st.cache_resource` singleton |

Cache keys must include all filter params. Use named params (`:start_date`) not f-string SQL.

### 10.2 Database Indexes (already in `sql/indexes.sql`)

Critical paths are pre-indexed:

- `idx_enriched_topic_date`, `idx_enriched_state_date`, `idx_enriched_category_date`
- `idx_ftt_topic_date`, `idx_ftt_date_count`, `idx_ftt_trend_score`
- `idx_fst_state_date`, `idx_fsc_source_date`
- `idx_fet_status`, `idx_fem_entity_date`

No additional indexes required for initial launch. Monitor `pg_stat_statements` after 30 days.

### 10.3 Security Checklist

- [ ] Create read-only PostgreSQL role for Streamlit
- [ ] Store `GEMINI_API_KEY` in `.env`, never commit
- [ ] SQL validator blocks DDL/DML and multi-statement queries
- [ ] AI executor enforces `statement_timeout` and `LIMIT`
- [ ] Disable `st.components` arbitrary HTML unless sanitised
- [ ] Run Streamlit behind reverse proxy with auth (OAuth / SSO) in production

### 10.4 Launch Commands

```bash
# From project root
pip install -r requirements.txt

# Apply schema (if not done)
python run_schema.py

# Populate fact tables
python analytics/build_fact_tables.py --all

# Launch dashboard
streamlit run dashboard/app.py
```

### 10.5 Data Freshness Indicator

Display on every page footer:

```python
def render_freshness():
    df = run_query(
        "SELECT MAX(computed_at) AS last_run FROM fact_topic_trends"
    )
    st.caption(f"Fact tables last computed: {df['last_run'].iloc[0]} IST")
```

---

## Appendix A — Warehouse Table Quick Reference

| Table | Grain | Primary dashboard |
|-------|-------|-------------------|
| `news_enriched` | 1 row / article | Overview KPIs, drill-downs, AI |
| `topic_cluster` | 1 row / article | AI, cluster metadata |
| `fact_topic_trends` | 1 row / topic / day | Trending Topics, Overview timeline |
| `fact_category_trends` | 1 row / category / day | Category Analysis |
| `fact_state_trends` | 1 row / state / day | State Analysis, Overview map |
| `fact_source_coverage` | 1 row / source / day | Publisher Analysis, Overview table |
| `fact_entity_mentions` | 1 row / entity / day | AI Analytics (entity questions) |
| `fact_emerging_topics` | 1 row / topic / day | Trending Topics, Overview KPI |

## Appendix B — Implementation Sequence

1. **Week 1:** `dashboard/utils/db.py`, `components/charts.py`, `components/kpi_cards.py`, `app.py`
2. **Week 2:** Dashboards 1–3 (Overview, Trending, Category)
3. **Week 3:** Dashboards 4–5 (State, Publisher) + GeoJSON integration
4. **Week 4:** `genai/` layer + Dashboard 6 + cross-page drill-down
5. **Week 5:** Read-only DB role, auth proxy, performance tuning, UAT

---

*End of Streamlit Analytics Architecture Guide v2.0*
