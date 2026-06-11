"""
ingestion/newsapi_client.py
----------------------------
Fetches Indian news articles from NewsAPI.

Docs: https://newsapi.org/docs/endpoints/top-headlines

Free tier limits:
    - 100 requests / day
    - headlines only (no full content)
    - results capped at 100 per request
"""

from __future__ import annotations

from typing import Optional

import requests

from config import get_api_settings
from logging_config import get_logger

log = get_logger(__name__)

_BASE_URL   = "https://newsapi.org/v2/top-headlines"
_EVERYTHING = "https://newsapi.org/v2/everything"
_TIMEOUT    = 15  # seconds


class NewsAPIClient:
    """
    Client for NewsAPI.

    Usage:
        client = NewsAPIClient()
        articles = client.fetch_indian_news()
    """

    def __init__(self) -> None:
        self._api_key = get_api_settings().newsapi_key
        if not self._api_key:
            raise ValueError("NEWSAPI_KEY is not set in .env")

    def _get(self, url: str, params: dict) -> dict:
        """Execute a GET request and return the parsed JSON response."""
        params["apiKey"] = self._api_key
        try:
            response = requests.get(url, params=params, timeout=_TIMEOUT)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.Timeout:
            log.error("NewsAPI request timed out after %ds.", _TIMEOUT)
            raise
        except requests.exceptions.HTTPError as exc:
            log.error("NewsAPI HTTP error: %s", exc)
            raise
        except requests.exceptions.RequestException as exc:
            log.error("NewsAPI request failed: %s", exc)
            raise

    def fetch_indian_news(
        self,
        page_size: int = 100,
        language: str = "en",
    ) -> list[dict]:
        """
        Fetch top Indian headlines.

        Returns raw article dicts exactly as NewsAPI returns them.
        SchemaMapper.from_newsapi() handles field normalisation.
        """
        log.info("NewsAPI: fetching top Indian headlines ...")
        params = {
            "country" : "in",
            "pageSize": min(page_size, 100),
            "language": language,
        }
        try:
            data     = self._get(_BASE_URL, params)
            articles = data.get("articles", [])
            log.info("NewsAPI: fetched %d articles.", len(articles))
            return articles
        except Exception as exc:
            log.error("NewsAPI fetch_indian_news failed: %s", exc)
            return []

    def fetch_by_query(
        self,
        query: str,
        page_size: int = 100,
        language: str = "en",
        sort_by: str = "publishedAt",
    ) -> list[dict]:
        """
        Fetch articles matching a keyword query.
        Appends 'india' to scope results to Indian news.
        """
        full_query = f"{query} india"
        log.info("NewsAPI: querying '%s' ...", full_query)
        params = {
            "q"       : full_query,
            "pageSize": min(page_size, 100),
            "language": language,
            "sortBy"  : sort_by,
        }
        try:
            data     = self._get(_EVERYTHING, params)
            articles = data.get("articles", [])
            log.info("NewsAPI: fetched %d articles for query '%s'.", len(articles), query)
            return articles
        except Exception as exc:
            log.error("NewsAPI fetch_by_query failed for '%s': %s", query, exc)
            return []
