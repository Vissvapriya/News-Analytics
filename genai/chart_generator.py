"""Automatic Plotly chart selection from query results."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from dashboard.components.charts import apply_custom_theme


def generate_auto_chart(df: pd.DataFrame, question: str) -> go.Figure | None:
    """Detect column types and render an appropriate Plotly chart."""
    if df.empty or len(df.columns) < 2:
        return None

    cols = df.columns.tolist()
    date_col = next(
        (
            c
            for c in cols
            if "date" in c.lower()
            or "time" in c.lower()
            or pd.api.types.is_datetime64_any_dtype(df[c])
        ),
        None,
    )
    num_cols = df.select_dtypes(include="number").columns.tolist()
    cat_cols = [c for c in cols if c not in num_cols]

    title = f"Results: {question[:60]}"

    if date_col and num_cols:
        val_col = num_cols[0]
        color_col = cat_cols[0] if cat_cols else None
        fig = px.line(df, x=date_col, y=val_col, color=color_col, title=title, markers=True)
    elif cat_cols and num_cols:
        cat_col = cat_cols[0]
        val_col = num_cols[0]
        fig = px.bar(
            df.head(15),
            x=val_col,
            y=cat_col,
            orientation="h",
            title=title,
        )
        fig.update_layout(yaxis={"categoryorder": "total ascending"})
    elif len(num_cols) >= 2:
        fig = px.scatter(df, x=num_cols[0], y=num_cols[1], title=title)
    else:
        return None

    return apply_custom_theme(fig)
