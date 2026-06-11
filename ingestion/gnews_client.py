"""
ingestion/gnews_client.py
--------------------------
Fetches Indian news articles from GNews.

Docs: https://gnews.io/docs/

Free tier limits:
    - 100 requests / day
    - 10 articles per request
    - 1 request / second
"""

from __future__ import annotations

import time

import requests

from config import get_api_settings
from logging_config import get_logger

log = get_logger(__name__)

_BASE_URL = "https://gnews.io/api/v4"
_TIMEOUT  = 15  # seconds
_MAX_PER_REQUEST = 10   # GNews free tier hard cap


class GNewsClient:
    """
    Client for GNews API.

    Usage:
        client = GNewsClient()
        articles = client.fetch_indian_news()
    """

    def __init__(self) -> None:
        self._api_key = get_api_settings().gnews_key
        if not self._api_key:
            raise ValueError("GNEWS_API_KEY is not set in .env")

    def _get(self, endpoint: str, params: dict) -> dict:
        """Execute a GET request and return the parsed JSON response."""
        params["token"] = self._api_key
        url = f"{_BASE_URL}/{endpoint}"
        try:
            response = requests.get(url, params=params, timeout=_TIMEOUT)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.Timeout:
            log.error("GNews request timed out after %ds.", _TIMEOUT)
            raise
        except requests.exceptions.HTTPError as exc:
            log.error("GNews HTTP error: %s", exc)
            raise
        except requests.exceptions.RequestException as exc:
            log.error("GNews request failed: %s", exc)
            raise

    def fetch_indian_news(
        self,
        max_results: int = 10,
        language: str = "en",
        country: str = "in",
    ) -> list[dict]:
        """
        Fetch top Indian headlines from GNews.

        Returns raw article dicts exactly as GNews returns them.
        SchemaMapper.from_gnews() handles field normalisation.
        """
        log.info("GNews: fetching top Indian headlines ...")
        params = {
            "country" : country,
            "lang"    : language,
            "max"     : min(max_results, _MAX_PER_REQUEST),
        }
        try:
            data     = self._get("top-headlines", params)
            articles = data.get("articles", [])
            log.info("GNews: fetched %d articles.", len(articles))
            return articles
        except Exception as exc:
            log.error("GNews fetch_indian_news failed: %s", exc)
            return []

    def fetch_by_query(
        self,
        query: str,
        max_results: int = 10,
        language: str = "en",
        country: str = "in",
    ) -> list[dict]:
        """
        Search GNews for articles matching a keyword query.
        Rate-limited to 1 req/s on the free tier — adds a 1s delay.
        """
        log.info("GNews: querying '%s' ...", query)
        params = {
            "q"      : query,
            "lang"   : language,
            "country": country,
            "max"    : min(max_results, _MAX_PER_REQUEST),
        }
        try:
            time.sleep(1)   # free tier rate limit
            data     = self._get("search", params)
            articles = data.get("articles", [])
            log.info("GNews: fetched %d articles for query '%s'.", len(articles), query)
            return articles
        except Exception as exc:
            log.error("GNews fetch_by_query failed for '%s': %s", query, exc)
            return []
