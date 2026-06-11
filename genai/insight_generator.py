"""Gemini-powered narrative insights from query results."""

from __future__ import annotations

import pandas as pd


def generate_insights(
    df: pd.DataFrame,
    question: str,
    api_key: str,
    model_name: str = "gemini-2.0-flash",
) -> str:
    """Generate executive bullet-point insights from query results."""
    if df.empty:
        return "No data returned for this query. Try rephrasing your question or widening the date range."

    import google.generativeai as genai

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(model_name)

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

    response = model.generate_content(prompt)
    return response.text.strip()
