"""
ingestion/ingest_news.py
------------------------
Orchestrates the full ingestion pipeline:

    1. Fetch from NewsAPI
    2. Fetch from GNews
    3. Fetch from NewsData.io
    4. Map all responses to unified schema
    5. Deduplicate across sources (by article_id)
    6. Upsert into raw_news (idempotent — safe to re-run)
    7. Log ingestion summary

Usage:
    python ingestion/ingest_news.py

All errors are caught per-source — one dead API never blocks the others.
"""

from __future__ import annotations

import sys
import os
from datetime import datetime, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.database_manager import DatabaseManager
from ingestion.newsapi_client import NewsAPIClient
from ingestion.gnews_client import GNewsClient
from ingestion.newsdata_client import NewsDataClient
from ingestion.schema_mapper import SchemaMapper
from logging_config import setup_logging, get_logger

setup_logging()
log = get_logger(__name__)


# ── per-source fetch helpers ──────────────────────────────────────────────────

def _fetch_newsapi(mapper: SchemaMapper) -> list[dict]:
    """Fetch from NewsAPI and return mapped articles. Returns [] on failure."""
    try:
        client   = NewsAPIClient()
        raw      = client.fetch_indian_news(page_size=100)
        mapped   = mapper.from_newsapi(raw)
        log.info("NewsAPI: %d articles ready for insertion.", len(mapped))
        return mapped
    except ValueError as exc:
        log.warning("NewsAPI skipped: %s", exc)
        return []
    except Exception as exc:
        log.error("NewsAPI ingestion failed: %s", exc)
        return []


def _fetch_gnews(mapper: SchemaMapper) -> list[dict]:
    """Fetch from GNews and return mapped articles. Returns [] on failure."""
    try:
        client   = GNewsClient()
        raw      = client.fetch_indian_news(max_results=10)
        mapped   = mapper.from_gnews(raw)
        log.info("GNews: %d articles ready for insertion.", len(mapped))
        return mapped
    except ValueError as exc:
        log.warning("GNews skipped: %s", exc)
        return []
    except Exception as exc:
        log.error("GNews ingestion failed: %s", exc)
        return []


def _fetch_newsdata(mapper: SchemaMapper) -> list[dict]:
    """Fetch from NewsData.io and return mapped articles. Returns [] on failure."""
    try:
        client   = NewsDataClient()
        raw      = client.fetch_indian_news(max_pages=1)
        mapped   = mapper.from_newsdata(raw)
        log.info("NewsData: %d articles ready for insertion.", len(mapped))
        return mapped
    except ValueError as exc:
        log.warning("NewsData skipped: %s", exc)
        return []
    except Exception as exc:
        log.error("NewsData ingestion failed: %s", exc)
        return []


# ── deduplication ─────────────────────────────────────────────────────────────

def _deduplicate(articles: list[dict]) -> list[dict]:
    """
    Remove duplicates by article_id within the current batch.

    Cross-run deduplication is handled at the DB layer via
    ON CONFLICT DO NOTHING in the upsert call.
    """
    seen: set[str] = set()
    unique: list[dict] = []
    for article in articles:
        aid = article["article_id"]
        if aid not in seen:
            seen.add(aid)
            unique.append(article)

    duplicates = len(articles) - len(unique)
    if duplicates:
        log.info("Deduplication: removed %d in-batch duplicates.", duplicates)
    return unique


# ── main pipeline ─────────────────────────────────────────────────────────────

def run_ingestion() -> dict:
    """
    Run the full ingestion pipeline.

    Returns a summary dict:
        {
            "newsapi"   : int,   # articles fetched
            "gnews"     : int,
            "newsdata"  : int,
            "total_raw" : int,   # before dedup
            "inserted"  : int,   # after dedup + upsert
            "started_at": str,
            "finished_at": str,
        }
    """
    started_at = datetime.now(timezone.utc)
    log.info("=" * 55)
    log.info("Ingestion pipeline started at %s", started_at.isoformat())
    log.info("=" * 55)

    mapper = SchemaMapper()

    # ── fetch from all sources (independent — failures are isolated) ──────────
    newsapi_articles  = _fetch_newsapi(mapper)
    gnews_articles    = _fetch_gnews(mapper)
    newsdata_articles = _fetch_newsdata(mapper)

    # ── combine and deduplicate ────────────────────────────────────────────────
    all_articles = newsapi_articles + gnews_articles + newsdata_articles
    total_raw    = len(all_articles)
    log.info("Combined raw articles from all sources: %d", total_raw)

    if total_raw == 0:
        log.warning("No articles fetched from any source. Check API keys in .env")
        return {
            "newsapi"    : 0,
            "gnews"      : 0,
            "newsdata"   : 0,
            "total_raw"  : 0,
            "inserted"   : 0,
            "started_at" : started_at.isoformat(),
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }

    unique_articles = _deduplicate(all_articles)
    log.info("Unique articles after deduplication: %d", len(unique_articles))

    # ── upsert into raw_news ──────────────────────────────────────────────────
    # ON CONFLICT (article_id) DO NOTHING — safe to re-run at any frequency
    dm = DatabaseManager()
    inserted = 0
    try:
        inserted = _upsert_raw_news(dm, unique_articles)
        log.info("Inserted/updated %d articles into raw_news.", inserted)
    except Exception as exc:
        log.error("raw_news upsert failed: %s", exc)

    # ── summary ───────────────────────────────────────────────────────────────
    finished_at = datetime.now(timezone.utc)
    duration    = (finished_at - started_at).total_seconds()

    summary = {
        "newsapi"    : len(newsapi_articles),
        "gnews"      : len(gnews_articles),
        "newsdata"   : len(newsdata_articles),
        "total_raw"  : total_raw,
        "inserted"   : inserted,
        "started_at" : started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "duration_s" : round(duration, 2),
    }

    log.info("=" * 55)
    log.info("Ingestion complete in %.2fs", duration)
    log.info("  NewsAPI   : %d articles", summary["newsapi"])
    log.info("  GNews     : %d articles", summary["gnews"])
    log.info("  NewsData  : %d articles", summary["newsdata"])
    log.info("  Total raw : %d", summary["total_raw"])
    log.info("  Inserted  : %d", summary["inserted"])
    log.info("=" * 55)

    return summary


def _upsert_raw_news(dm: DatabaseManager, articles: list[dict]) -> int:
    """
    Insert articles into raw_news using ON CONFLICT DO NOTHING.
    Uses psycopg2 directly (same pattern as run_schema.py) to avoid
    SQLAlchemy text() parsing issues with dict-based batch execution.
    """
    if not articles:
        return 0

    from database.connection import get_engine

    sql = """
        INSERT INTO raw_news (
            article_id, title, description, content,
            source_name, source_url, author, url,
            published_at, category, country, language,
            ingested_at, api_source
        ) VALUES (
            %(article_id)s, %(title)s, %(description)s, %(content)s,
            %(source_name)s, %(source_url)s, %(author)s, %(url)s,
            %(published_at)s, %(category)s, %(country)s, %(language)s,
            %(ingested_at)s, %(api_source)s
        )
        ON CONFLICT (article_id) DO NOTHING
    """

    engine   = get_engine()
    raw_conn = engine.raw_connection()
    inserted = 0
    try:
        raw_conn.autocommit = False
        cursor = raw_conn.cursor()
        cursor.executemany(sql, articles)
        inserted = cursor.rowcount if cursor.rowcount != -1 else len(articles)
        raw_conn.commit()
        cursor.close()
    except Exception:
        raw_conn.rollback()
        raise
    finally:
        raw_conn.close()

    return inserted


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    summary = run_ingestion()
    sys.exit(0 if summary["inserted"] >= 0 else 1)
