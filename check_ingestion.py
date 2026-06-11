"""
check_ingestion.py
------------------
Quick status check — shows what's in raw_news.

Run:
    python check_ingestion.py
"""
from database.database_manager import DatabaseManager
from logging_config import setup_logging

setup_logging()
dm = DatabaseManager()

# ── total count ───────────────────────────────────────────
total = dm.row_count("raw_news")
print(f"\nTotal articles in raw_news: {total}")

if total == 0:
    print("\nNo articles found. Run: python ingestion/ingest_news.py")
    exit(0)

# ── breakdown by source ───────────────────────────────────
print("\nBy API source:")
print(dm.fetch(
    "SELECT api_source, COUNT(*) AS articles "
    "FROM raw_news GROUP BY api_source ORDER BY articles DESC"
).to_string(index=False))

# ── most recent articles ──────────────────────────────────
print("\nLatest 5 articles:")
print(dm.fetch(
    "SELECT title, source_name, api_source, ingested_at "
    "FROM raw_news ORDER BY ingested_at DESC LIMIT 5"
).to_string(index=False))

# ── ingestion time range ──────────────────────────────────
print("\nIngestion time range:")
print(dm.fetch(
    "SELECT MIN(ingested_at) AS first_ingested, "
    "MAX(ingested_at) AS last_ingested FROM raw_news"
).to_string(index=False))
