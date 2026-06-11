"""Gemini API client wrapper using project config."""

from __future__ import annotations

from config import get_api_settings


def get_gemini_api_key() -> str:
    key = get_api_settings().gemini_key
    # Handle case where Pydantic returns FieldInfo instead of value
    if key is None or hasattr(key, '__class__') and key.__class__.__name__ == 'FieldInfo':
        return ""
    # Ensure it's a string
    if not isinstance(key, str):
        return str(key)
    return key


def is_gemini_configured() -> bool:
    key = get_gemini_api_key()
    return bool(key and isinstance(key, str) and key.strip() and not key.startswith("<"))
