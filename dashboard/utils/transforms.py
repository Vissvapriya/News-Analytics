"""Shared Pandas transformations for dashboard pages."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd


def compute_share_pct(df: pd.DataFrame, count_col: str) -> pd.DataFrame:
    total = df[count_col].sum()
    out = df.copy()
    out["share_pct"] = (out[count_col] / total * 100).round(1) if total else 0.0
    return out


def format_kpi_metrics(row: pd.Series) -> list[dict]:
    return [
        {"label": "Total Articles", "value": f"{int(row['total_articles']):,}"},
        {"label": "Active Topics", "value": f"{int(row['total_topics']):,}"},
        {"label": "News Sources", "value": f"{int(row['total_sources']):,}"},
        {"label": "States Covered", "value": f"{int(row['total_states']):,}"},
        {
            "label": "Emerging Stories",
            "value": f"{int(row['emerging_count']):,}",
            "help": "Topics with status = emerging in selected period",
        },
    ]


def aggregate_timeline_with_ma(df: pd.DataFrame, window: int = 7) -> pd.DataFrame:
    out = df.sort_values("trend_date").copy()
    out["rolling_7d"] = out["total_articles"].rolling(window, min_periods=1).mean()
    return out


def build_heatmap_pivot(df: pd.DataFrame, value_col: str = "article_count") -> pd.DataFrame:
    return (
        df.pivot(index="topic_cluster", columns="trend_date", values=value_col)
        .fillna(0)
    )


def rank_topics_latest(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "trend_score" in out.columns:
        out["rank"] = out["trend_score"].rank(ascending=False, method="dense").astype(int)
    return out


def apply_rolling_average(
    df: pd.DataFrame,
    group_col: str,
    value_col: str,
    window: int = 7,
) -> pd.DataFrame:
    out = df.sort_values([group_col, "trend_date"]).copy()
    out[f"rolling_{window}d"] = out.groupby(group_col)[value_col].transform(
        lambda x: x.rolling(window, min_periods=1).mean()
    )
    return out


def filter_categories(df: pd.DataFrame, selected: list[str]) -> pd.DataFrame:
    if selected:
        return df[df["category"].isin(selected)]
    return df


def compute_publisher_share(df: pd.DataFrame) -> pd.DataFrame:
    out = compute_share_pct(df, "article_count")
    return out.sort_values("article_count", ascending=False)


def parse_category_breakdown(df: pd.DataFrame) -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        breakdown = row.get("category_breakdown") or {}
        if isinstance(breakdown, str):
            breakdown = json.loads(breakdown)
        if not isinstance(breakdown, dict):
            continue
        for cat, count in breakdown.items():
            records.append({
                "state_name": row["state_name"],
                "category": cat,
                "count": int(count),
            })
    return pd.DataFrame(records)


def classify_publisher_type(row: pd.Series) -> str:
    breadth = row.get("avg_category_breadth", 0) or 0
    if breadth >= 5:
        return "Generalist"
    if breadth <= 2:
        return "Specialist"
    return "Mixed"
