"""SQL safety validation for AI-generated queries."""

from __future__ import annotations

import re

FORBIDDEN_PATTERN = re.compile(
    r"\b("
    r"insert|update|delete|drop|alter|truncate|create|grant|revoke|"
    r"replace|merge|call|execute|copy|pg_sleep|pg_read_file|into\b"
    r")\b",
    re.IGNORECASE,
)


def validate_sql_safety(query: str) -> tuple[bool, str]:
    """
    Validate that a query is safe to execute.

    Returns (is_valid, error_message).
    """
    if not query or not query.strip():
        return False, "Empty query."

    clean = query.strip().rstrip(";")

    if not clean.lower().startswith("select"):
        return False, "Only SELECT statements are allowed."

    if ";" in clean:
        return False, "Multi-statement queries are not allowed."

    if FORBIDDEN_PATTERN.search(clean):
        return False, "Query contains forbidden SQL keywords."

    return True, ""
