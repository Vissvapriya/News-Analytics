"""Gemini-powered narrative insights from query results."""

from __future__ import annotations

import pandas as pd


def generate_insights(
    df: pd.DataFrame,
    question: str,
    api_key: str,
    model_name: str = "gemini-1.5-flash",
) -> str:
    """Generate executive bullet-point insights from query results.

    Automatically retries up to 3 times with exponential backoff on 429 quota errors.
    Falls back to gemini-1.5-flash-8b if the primary model is also rate-limited.
    """
    if df.empty:
        return "No data returned for this query. Try rephrasing your question or widening the date range."

    import time
    import google.generativeai as genai

    genai.configure(api_key=api_key)

    try:
        data_summary = df.head(15).to_markdown(index=False)
    except Exception:
        data_summary = df.head(15).to_string(index=False)

    prompt = f"""You are an expert Indian news analyst. Review this dataset and provide insights.

User Question: {question}

Data Results ({len(df)} rows, showing up to 15):
{data_summary}

Provide 3 high-impact bullet points in executive summary style.
Highlight trends, outliers, and actionable observations. Be concise."""

    models_to_try = [model_name, "gemini-1.5-flash-8b"]
    last_exc: Exception | None = None

    for attempt_model in models_to_try:
        model = genai.GenerativeModel(attempt_model)
        for attempt in range(3):
            try:
                response = model.generate_content(prompt)
                return response.text.strip()
            except Exception as exc:
                last_exc = exc
                err_str = str(exc)
                if "429" in err_str or "quota" in err_str.lower():
                    wait = 2 ** attempt * 15  # 15s, 30s, 60s
                    time.sleep(wait)
                else:
                    raise

    return (
        f"⚠️ Gemini quota exceeded — insights unavailable right now.\n\n"
        f"Last error: {last_exc}\n\n"
        "💡 Try again in a few minutes, or get a new API key at https://aistudio.google.com"
    )
