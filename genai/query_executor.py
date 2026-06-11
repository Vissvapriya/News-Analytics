"""Safe read-only query execution for AI-generated SQL."""

from __future__ import annotations

import re

import pandas as pd

from database.database_manager import DatabaseManager
from genai.sql_validator import validate_sql_safety

MAX_ROWS = 500
DEFAULT_LIMIT = 20


def enforce_limit(sql: str, max_rows: int = DEFAULT_LIMIT) -> str:
    """Append LIMIT if not present."""
    clean = sql.strip().rstrip(";")
    if not re.search(r"\blimit\s+\d+", clean, re.IGNORECASE):
        clean = f"{clean} LIMIT {max_rows}"
    return clean


def post_process_results(df: pd.DataFrame, max_rows: int = MAX_ROWS) -> pd.DataFrame:
    """Normalise types for chart generation."""
    if df.empty:
        return df
    out = df.head(max_rows).copy()
    for col in out.columns:
        if "date" in col.lower():
            out[col] = pd.to_datetime(out[col], errors="coerce")
    return out


def execute_safe_query(
    sql: str,
    row_limit: int = DEFAULT_LIMIT,
    dm: DatabaseManager | None = None,
) -> tuple[pd.DataFrame, str]:
    """
    Validate and execute an AI-generated query.

    Returns (dataframe, error_message). error_message is empty on success.
    """
    is_valid, err = validate_sql_safety(sql)
    if not is_valid:
        return pd.DataFrame(), err

    safe_sql = enforce_limit(sql, min(row_limit, MAX_ROWS))
    manager = dm or DatabaseManager()

    try:
        df = manager.fetch(safe_sql)
        return post_process_results(df, MAX_ROWS), ""
    except Exception as exc:
        return pd.DataFrame(), str(exc)
