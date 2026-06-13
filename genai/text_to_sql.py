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


def generate_sql(question: str, api_key: str, model_name: str = "gemini-1.5-flash") -> str:
    """Generate SQL from a natural language question using Gemini.

    Automatically retries up to 3 times with exponential backoff on 429 quota errors.
    Falls back to gemini-1.5-flash-8b if the primary model is also rate-limited.
    """
    import time
    import google.generativeai as genai

    genai.configure(api_key=api_key)

    # Model fallback chain: primary → lighter fallback
    models_to_try = [model_name, "gemini-1.5-flash-8b"]
    last_exc: Exception | None = None

    for attempt_model in models_to_try:
        model = genai.GenerativeModel(attempt_model)
        for attempt in range(3):
            try:
                response = model.generate_content([SYSTEM_PROMPT, question])
                return _clean_sql_response(response.text)
            except Exception as exc:
                last_exc = exc
                err_str = str(exc)
                if "429" in err_str or "quota" in err_str.lower():
                    wait = 2 ** attempt * 15  # 15s, 30s, 60s
                    time.sleep(wait)
                else:
                    raise  # Non-quota errors bubble up immediately

    raise RuntimeError(
        f"Gemini quota exceeded on all models after retries. Last error: {last_exc}\n\n"
        "💡 Fix: Get a free API key at https://aistudio.google.com and add it to .env as GEMINI_API_KEY=..."
    )
