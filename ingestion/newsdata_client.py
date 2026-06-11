"""
ingestion/newsdata_client.py
-----------------------------
Fetches Indian news articles from NewsData.io.

Docs: https://newsdata.io/documentation

Free tier limits:
    - 200 requests / day
    - 10 articles per response
    - Supports pagination via nextPage token
"""

from __future__ import annotations

from typing import Optional

import requests

from config import get_api_settings
from logging_config import get_logger

log = get_logger(__name__)

_BASE_URL = "https://newsdata.io/api/1/news"
_TIMEOUT  = 15   # seconds


class NewsDataClient:
    """
    Client for NewsData.io API.

    Usage:
        client = NewsDataClient()
        articles = client.fetch_indian_news()
    """

    def __init__(self) -> None:
        self._api_key = get_api_settings().newsdata_key
        if not self._api_key:
            raise ValueError("NEWSDATA_API_KEY is not set in .env")

    def _get(self, params: dict) -> dict:
        """Execute a GET request and return the parsed JSON response."""
        params["apikey"] = self._api_key
        try:
            response = requests.get(_BASE_URL, params=params, timeout=_TIMEOUT)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.Timeout:
            log.error("NewsData request timed out after %ds.", _TIMEOUT)
            raise
        except requests.exceptions.HTTPError as exc:
            log.error("NewsData HTTP error: %s", exc)
            raise
        except requests.exceptions.RequestException as exc:
            log.error("NewsData request failed: %s", exc)
            raise

    def fetch_indian_news(
        self,
        language: str = "en",
        max_pages: int = 1,
    ) -> list[dict]:
        """
        Fetch latest Indian news from NewsData.io.

        Supports pagination — each page returns up to 10 articles.
        max_pages controls how many pages to fetch (free tier: keep at 1-2).

        Returns raw article dicts exactly as NewsData.io returns them.
        SchemaMapper.from_newsdata() handles field normalisation.
        """
        log.info("NewsData: fetching Indian news (max_pages=%d) ...", max_pages)

        all_articles: list[dict] = []
        next_page: Optional[str] = None
        pages_fetched = 0

        while pages_fetched < max_pages:
            params: dict = {
                "country" : "in",
                "language": language,
            }
            if next_page:
                params["page"] = next_page

            try:
                data = self._get(params)
            except Exception as exc:
                log.error("NewsData pagination stopped at page %d: %s", pages_fetched + 1, exc)
                break

            if data.get("status") != "success":
                log.error("NewsData API error: %s", data.get("message", "unknown"))
                break

            articles = data.get("results", [])
            all_articles.extend(articles)
            pages_fetched += 1
            log.debug("NewsData: page %d fetched, %d articles.", pages_fetched, len(articles))

            next_page = data.get("nextPage")
            if not next_page:
                break   # no more pages

        log.info("NewsData: fetched %d total articles.", len(all_articles))
        return all_articles

    def fetch_by_query(
        self,
        query: str,
        language: str = "en",
        max_pages: int = 1,
    ) -> list[dict]:
        """
        Search NewsData.io for articles matching a keyword query.
        """
        log.info("NewsData: querying '%s' ...", query)

        all_articles: list[dict] = []
        next_page: Optional[str] = None
        pages_fetched = 0

        while pages_fetched < max_pages:
            params: dict = {
                "q"       : query,
                "country" : "in",
                "language": language,
            }
            if next_page:
                params["page"] = next_page

            try:
                data = self._get(params)
            except Exception as exc:
                log.error("NewsData query pagination stopped: %s", exc)
                break

            if data.get("status") != "success":
                log.error("NewsData API error: %s", data.get("message", "unknown"))
                break

            articles = data.get("results", [])
            all_articles.extend(articles)
            pages_fetched += 1

            next_page = data.get("nextPage")
            if not next_page:
                break

        log.info(
            "NewsData: fetched %d articles for query '%s'.",
            len(all_articles), query,
        )
        return all_articles
