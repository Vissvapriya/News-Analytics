"""Plotly chart builders with unified Obsidian dark theme."""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd

from dashboard.utils.constants import OBSIDIAN_COLORWAY


def apply_custom_theme(fig: go.Figure) -> go.Figure:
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


# ── Executive Overview ────────────────────────────────────────────────────────

def draw_top_topics_bar(df):
    fig = px.bar(
        df,
        x="article_count",
        y="topic_cluster",
        orientation="h",
        title="Top 10 Topics by Volume",
        labels={"article_count": "Articles", "topic_cluster": "Topic"},
        color="article_count",
        color_continuous_scale="Teal",
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"}, showlegend=False)
    return apply_custom_theme(fig)


def draw_category_donut(df):
    fig = px.pie(
        df,
        values="article_count",
        names="category",
        hole=0.45,
        title="Category Distribution",
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    return apply_custom_theme(fig)


def draw_state_choropleth(df, geojson, featureidkey: str):
    fig = px.choropleth(
        df,
        geojson=geojson,
        locations="state_name",
        featureidkey=featureidkey,
        color="article_count",
        color_continuous_scale="Tealgrn",
        title="State Coverage Map",
        hover_data=["avg_sentiment"] if "avg_sentiment" in df.columns else None,
    )
    fig.update_geos(fitbounds="locations", visible=False)
    return apply_custom_theme(fig)


def draw_trend_timeline(df):
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["trend_date"],
            y=df["total_articles"],
            name="Daily Volume",
            mode="lines+markers",
            line=dict(color="#66FCF1"),
        )
    )
    if "rolling_7d" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df["trend_date"],
                y=df["rolling_7d"],
                name="7-Day Avg",
                mode="lines",
                line=dict(dash="dot", color="#C5A059"),
            )
        )
    fig.update_layout(
        title="News Volume Timeline",
        xaxis_title="Date",
        yaxis_title="Articles",
    )
    return apply_custom_theme(fig)


# ── Trending Topics ───────────────────────────────────────────────────────────

def draw_trend_leaderboard(df):
    fig = px.bar(
        df.head(20),
        x="trend_score",
        y="topic_cluster",
        orientation="h",
        color="growth_rate",
        color_continuous_scale="RdYlGn",
        title="Trend Score Rankings",
        labels={"trend_score": "Trend Score", "growth_rate": "Growth %"},
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"})
    return apply_custom_theme(fig)


def draw_topic_heatmap(pivot_df):
    fig = px.imshow(
        pivot_df,
        labels=dict(x="Date", y="Topic", color="Articles"),
        title="Topic Volume Heatmap (Top 15)",
        color_continuous_scale="Teal",
        aspect="auto",
    )
    return apply_custom_theme(fig)


def draw_topic_timeline(df, topic: str):
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Bar(x=df["trend_date"], y=df["article_count"], name="Volume"),
        secondary_y=False,
    )
    if "trend_score" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df["trend_date"],
                y=df["trend_score"],
                name="Trend Score",
                mode="lines+markers",
                line=dict(color="#C5A059"),
            ),
            secondary_y=True,
        )
    fig.update_layout(title=f"Timeline: {topic[:60]}")
    fig.update_yaxes(title_text="Articles", secondary_y=False)
    fig.update_yaxes(title_text="Trend Score", secondary_y=True)
    return apply_custom_theme(fig)


def draw_velocity_scatter(df):
    # Coerce key columns to numeric to avoid Plotly type errors
    df2 = df.copy()
    for col in ("growth_rate", "article_count", "trend_score", "avg_sentiment"):
        if col in df2.columns:
            df2[col] = pd.to_numeric(df2[col], errors="coerce")

    # Ensure size column is non-null and non-negative; map NaN -> 0
    if "trend_score" in df2.columns:
        df2["trend_score"] = df2["trend_score"].fillna(0).abs().astype(float)

    # Use a safe dataframe for plotting
    fig = px.scatter(
        df2,
        x="growth_rate",
        y="article_count",
        size="trend_score" if "trend_score" in df2.columns else None,
        color="avg_sentiment" if "avg_sentiment" in df2.columns else None,
        hover_name="topic_cluster" if "topic_cluster" in df2.columns else None,
        color_continuous_scale="RdYlGn",
        title="Growth Velocity vs Volume",
    )
    return apply_custom_theme(fig)


# ── Category Analysis ─────────────────────────────────────────────────────────

def draw_stacked_area(df, normalize: bool = False):
    fig = px.area(
        df,
        x="trend_date",
        y="article_count",
        color="category",
        title="Category Volume Over Time (Stacked)",
        groupnorm="fraction" if normalize else None,
    )
    return apply_custom_theme(fig)


def draw_category_trend_lines(df, y_col: str = "rolling_7d"):
    fig = px.line(
        df,
        x="trend_date",
        y=y_col,
        color="category",
        title="7-Day Rolling Average by Category",
    )
    return apply_custom_theme(fig)


def draw_category_ranking_bar(df):
    fig = px.bar(
        df,
        x="article_count",
        y="category",
        orientation="h",
        color="growth_rate",
        color_continuous_scale="RdYlGn",
        title="Category Rankings",
        hover_data=["source_count", "avg_sentiment", "volume_rank"],
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"})
    return apply_custom_theme(fig)


# ── State Analysis ────────────────────────────────────────────────────────────

def draw_state_trend_line(df, state: str):
    fig = px.line(
        df,
        x="trend_date",
        y="article_count",
        title=f"{state} — Volume Trend",
        markers=True,
    )
    return apply_custom_theme(fig)


def draw_state_category_stack(df_long, state: str):
    sub = df_long[df_long["state_name"] == state]
    fig = px.bar(
        sub,
        x="category",
        y="count",
        title=f"{state} — Category Mix",
        color="category",
    )
    return apply_custom_theme(fig)


def draw_state_heatmap(pivot_df):
    fig = px.imshow(
        pivot_df,
        labels=dict(color="Articles"),
        color_continuous_scale="Teal",
        aspect="auto",
    )
    fig.update_layout(title="State Volume Heatmap")
    return apply_custom_theme(fig)


def draw_state_topics_bar(df):
    fig = px.bar(
        df,
        x="article_count",
        y="topic_cluster",
        orientation="h",
        title="Top Topics by State",
        color="article_count",
        color_continuous_scale="Teal",
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"}, showlegend=False)
    return apply_custom_theme(fig)


# ── Publisher Analysis ────────────────────────────────────────────────────────

def draw_publisher_treemap(df):
    fig = px.treemap(
        df,
        path=["source_name"],
        values="article_count",
        color="avg_sentiment",
        color_continuous_scale="RdBu",
        title="Publisher Coverage Share & Sentiment",
    )
    return apply_custom_theme(fig)


def draw_publisher_bar(df):
    fig = px.bar(
        df.head(20),
        x="article_count",
        y="source_name",
        orientation="h",
        color="share_pct",
        color_continuous_scale="Teal",
        title="Publisher Rankings",
        hover_data=["dominant_category", "dominant_topic", "avg_sentiment"]
        if "dominant_category" in df.columns
        else ["avg_sentiment"],
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"})
    return apply_custom_theme(fig)


def draw_source_trend_lines(df):
    fig = px.line(
        df,
        x="coverage_date",
        y="article_count",
        color="source_name",
        title="Publisher Output Over Time",
        markers=True,
    )
    return apply_custom_theme(fig)


def draw_concentration_line(df):
    fig = px.line(
        df,
        x="coverage_date",
        y="top5_share_pct",
        title="Top-5 Publisher Concentration (% of ecosystem)",
        markers=True,
    )
    fig.update_layout(yaxis=dict(range=[0, 100]))
    return apply_custom_theme(fig)


def draw_topic_ownership_heatmap(pivot_df):
    fig = px.imshow(
        pivot_df,
        labels=dict(color="Articles"),
        color_continuous_scale="Teal",
        aspect="auto",
    )
    fig.update_layout(title="Topic Ownership Matrix (Top Publishers)")
    return apply_custom_theme(fig)
