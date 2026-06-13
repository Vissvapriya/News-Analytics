"""observability tool for tracking page diagnostics in Streamlit dashboards."""

from __future__ import annotations

import time
import pandas as pd
import streamlit as st
from database.connection import get_engine

class DiagnosticsTracker:
    def __init__(self, page_name: str):
        self.page_name = page_name
        self.start_time = time.time()
        self.db_connected = False
        self.queries = []
        self.charts = []
        
        # Test database connection eagerly
        try:
            from sqlalchemy import text
            engine = get_engine()
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            self.db_connected = True
        except Exception:
            self.db_connected = False

    def log_query(self, query_name: str, df: pd.DataFrame, success: bool = True, err_msg: str = ""):
        rows = len(df) if isinstance(df, pd.DataFrame) else 0
        shape = df.shape if isinstance(df, pd.DataFrame) else (0, 0)
        self.queries.append({
            "name": query_name,
            "success": success,
            "rows": rows,
            "shape": shape,
            "error": err_msg
        })

    def log_chart(self, chart_name: str, success: bool = True, err_msg: str = ""):
        self.charts.append({
            "name": chart_name,
            "success": success,
            "error": err_msg
        })

    def display(self, placeholder):
        duration = time.time() - self.start_time
        lines = []
        lines.append("=========================================")
        lines.append(f"PAGE LOADED: {self.page_name}")
        lines.append(f"Database Connected: {str(self.db_connected).upper()}")
        lines.append(f"Execution Time: {duration:.3f}s")
        lines.append("\nQuery Executions:")
        if not self.queries:
            lines.append("  (None)")
        for q in self.queries:
            status = "SUCCESS" if q["success"] else f"FAILED ({q['error']})"
            lines.append(f"  - {q['name']}: {status} | Rows = {q['rows']} | Shape = {q['shape']}")
        
        lines.append("\nChart Generation:")
        if not self.charts:
            lines.append("  (None)")
        for c in self.charts:
            status = "SUCCESS" if c["success"] else f"FAILED ({c['error']})"
            lines.append(f"  - {c['name']}: {status}")
        lines.append("=========================================")
        
        placeholder.code("\n".join(lines))
