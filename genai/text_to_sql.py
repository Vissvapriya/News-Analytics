"""Gemini-powered natural language to SQL translation."""

from __future__ import annotations

import re

from genai.schema_context import WAREHOUSE_SCHEMA

SYSTEM_PROMPT = f"""You are a PostgreSQL expert for an Indian news analytics warehouse.
Given a user's natural language question, return ONLY a valid PostgreSQL SELECT query.

{WAREHOUSE_SCHEMA}

Rules:
1. Return ONLY the SQL string. No markdown, no backticks, no explanation.
2. The query MUST be a SELECT statement. Never INSERT, UPDATE, DELETE, DROP, ALTER.
3. Use ILIKE for fuzzy matching on state names, source names, and topics.
4. Default LIMIT 20 for list queries unless the user specifies otherwise.
5. Prefer fact_* tables for aggregations; use news_enriched for article-level detail.
6. Date columns: trend_date, coverage_date, detection_date, mention_date, published_at.
7. For date filters use published_at::date or the appropriate fact table date column.
"""


def _clean_sql_response(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    if cleaned.lower().startswith("sql"):
        cleaned = cleaned[3:].strip()
    return cleaned.rstrip(";")


def generate_sql(question: str, api_key: str, model_name: str = "gemini-2.0-flash") -> str:
    """Generate SQL from a natural language question using Gemini."""
    import google.generativeai as genai

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(model_name)
    response = model.generate_content([SYSTEM_PROMPT, question])
    return _clean_sql_response(response.text)
