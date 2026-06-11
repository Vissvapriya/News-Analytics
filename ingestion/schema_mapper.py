"""
ingestion/schema_mapper.py
--------------------------
Converts raw API responses from NewsAPI, GNews, and NewsData.io
into the single unified schema that maps to the raw_news table.

Unified output schema (matches raw_news DDL exactly):
    article_id, title, description, content, source_name,
    source_url, author, url, published_at, category,
    country, language, ingested_at, api_source
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Optional

from logging_config import get_logger

log = get_logger(__name__)

# ── constants ─────────────────────────────────────────────────────────────────
_DEFAULT_COUNTRY  = "in"
_DEFAULT_LANGUAGE = "en"


# ── helpers ───────────────────────────────────────────────────────────────────

def _make_article_id(source_name: str, url: str) -> str:
    """SHA-256 of (source_name + url) — deterministic dedup key."""
    raw = f"{source_name.lower().strip()}|{url.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _parse_datetime(value: Any) -> Optional[datetime]:
    """
    Parse a datetime string into a timezone-aware UTC datetime.
    Returns None if parsing fails — the mapper will skip the article.
    """
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    formats = [
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%d %H:%M:%S",
        "%a, %d %b %Y %H:%M:%S %z",    # RSS format
        "%Y-%m-%d",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(str(value).strip(), fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    log.warning("Could not parse datetime: %s", value)
    return None


def _clean_text(value: Any) -> Optional[str]:
    """Strip whitespace; return None for empty strings."""
    if not value:
        return None
    cleaned = str(value).strip()
    return cleaned if cleaned else None


# ── SchemaMapper ──────────────────────────────────────────────────────────────

class SchemaMapper:
    """
    Stateless mapper — call the appropriate method for each API source.

    Each method accepts the raw list of article dicts returned by the
    client and returns a list of unified dicts ready for DB insertion.
    Articles that are missing mandatory fields (title, url, published_at)
    are silently dropped with a warning log.
    """

    # ── NewsAPI ───────────────────────────────────────────────────────────────

    def from_newsapi(self, articles: list[dict]) -> list[dict]:
        """
        Map NewsAPI article list to unified schema.

        NewsAPI shape:
            source.name, author, title, description, url,
            urlToImage, publishedAt, content
        """
        unified = []
        now = datetime.now(timezone.utc)

        for raw in articles:
            try:
                title = _clean_text(raw.get("title"))
                url   = _clean_text(raw.get("url"))
                pub   = _parse_datetime(raw.get("publishedAt"))

                if not title or not url or not pub:
                    log.debug("NewsAPI: skipping article missing required fields.")
                    continue

                source      = raw.get("source") or {}
                source_name = _clean_text(source.get("name")) or "NewsAPI"

                unified.append({
                    "article_id" : _make_article_id(source_name, url),
                    "title"      : title,
                    "description": _clean_text(raw.get("description")),
                    "content"    : _clean_text(raw.get("content")),
                    "source_name": source_name,
                    "source_url" : None,
                    "author"     : _clean_text(raw.get("author")),
                    "url"        : url,
                    "published_at": pub,
                    "category"   : None,
                    "country"    : _DEFAULT_COUNTRY,
                    "language"   : _DEFAULT_LANGUAGE,
                    "ingested_at": now,
                    "api_source" : "newsapi",
                })
            except Exception as exc:
                log.warning("NewsAPI mapper error on article: %s", exc)
                continue

        log.debug("NewsAPI mapper: %d/%d articles mapped.", len(unified), len(articles))
        return unified

    # ── GNews ─────────────────────────────────────────────────────────────────

    def from_gnews(self, articles: list[dict]) -> list[dict]:
        """
        Map GNews article list to unified schema.

        GNews shape:
            title, description, content, url, image,
            publishedAt, source.name, source.url
        """
        unified = []
        now = datetime.now(timezone.utc)

        for raw in articles:
            try:
                title = _clean_text(raw.get("title"))
                url   = _clean_text(raw.get("url"))
                pub   = _parse_datetime(raw.get("publishedAt"))

                if not title or not url or not pub:
                    log.debug("GNews: skipping article missing required fields.")
                    continue

                source      = raw.get("source") or {}
                source_name = _clean_text(source.get("name")) or "GNews"
                source_url  = _clean_text(source.get("url"))

                unified.append({
                    "article_id" : _make_article_id(source_name, url),
                    "title"      : title,
                    "description": _clean_text(raw.get("description")),
                    "content"    : _clean_text(raw.get("content")),
                    "source_name": source_name,
                    "source_url" : source_url,
                    "author"     : None,
                    "url"        : url,
                    "published_at": pub,
                    "category"   : None,
                    "country"    : _DEFAULT_COUNTRY,
                    "language"   : _DEFAULT_LANGUAGE,
                    "ingested_at": now,
                    "api_source" : "gnews",
                })
            except Exception as exc:
                log.warning("GNews mapper error on article: %s", exc)
                continue

        log.debug("GNews mapper: %d/%d articles mapped.", len(unified), len(articles))
        return unified

    # ── NewsData.io ───────────────────────────────────────────────────────────

    def from_newsdata(self, articles: list[dict]) -> list[dict]:
        """
        Map NewsData.io article list to unified schema.

        NewsData.io shape:
            article_id, title, link, keywords, creator,
            video_url, description, content, pubDate,
            image_url, source_id, source_url, source_icon,
            language, country, category
        """
        unified = []
        now = datetime.now(timezone.utc)

        for raw in articles:
            try:
                title = _clean_text(raw.get("title"))
                url   = _clean_text(raw.get("link"))
                pub   = _parse_datetime(raw.get("pubDate"))

                if not title or not url or not pub:
                    log.debug("NewsData: skipping article missing required fields.")
                    continue

                source_name = _clean_text(raw.get("source_id")) or "NewsData"
                source_url  = _clean_text(raw.get("source_url"))

                # category is a list in NewsData — take first element
                raw_cat  = raw.get("category")
                category = None
                if isinstance(raw_cat, list) and raw_cat:
                    category = _clean_text(raw_cat[0])
                elif isinstance(raw_cat, str):
                    category = _clean_text(raw_cat)

                # country is a list in NewsData — take first element
                raw_country = raw.get("country")
                country = _DEFAULT_COUNTRY
                if isinstance(raw_country, list) and raw_country:
                    country = _clean_text(raw_country[0]) or _DEFAULT_COUNTRY
                elif isinstance(raw_country, str):
                    country = _clean_text(raw_country) or _DEFAULT_COUNTRY

                # creator is a list in NewsData
                raw_creator = raw.get("creator")
                author = None
                if isinstance(raw_creator, list) and raw_creator:
                    author = _clean_text(raw_creator[0])
                elif isinstance(raw_creator, str):
                    author = _clean_text(raw_creator)

                unified.append({
                    "article_id" : _make_article_id(source_name, url),
                    "title"      : title,
                    "description": _clean_text(raw.get("description")),
                    "content"    : _clean_text(raw.get("content")),
                    "source_name": source_name,
                    "source_url" : source_url,
                    "author"     : author,
                    "url"        : url,
                    "published_at": pub,
                    "category"   : category,
                    "country"    : country,
                    "language"   : _clean_text(raw.get("language")) or _DEFAULT_LANGUAGE,
                    "ingested_at": now,
                    "api_source" : "newsdata",
                })
            except Exception as exc:
                log.warning("NewsData mapper error on article: %s", exc)
                continue

        log.debug("NewsData mapper: %d/%d articles mapped.", len(unified), len(articles))
        return unified
