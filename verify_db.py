"""
verify_db.py
------------
End-to-end database validation script.

Run:
    python verify_db.py

Checks:
    1. PostgreSQL connection
    2. Database name + user
    3. All 9 warehouse tables exist
    4. Insert into raw_news
    5. Select from raw_news
    6. Delete test row
    7. Connection pool status
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone

from sqlalchemy import text

from database.connection import get_engine, dispose_engine
from database.database_manager import DatabaseManager
from logging_config import setup_logging

setup_logging()

SEP   = "-" * 50
PASS  = "[PASS]"
FAIL  = "[FAIL]"
steps = []


def check(label: str, passed: bool, detail: str = "") -> None:
    steps.append(passed)
    icon = PASS if passed else FAIL
    msg  = f"  {icon}  {label}"
    if detail:
        msg += f"\n       -> {detail}"
    print(msg)


def main() -> None:
    print(f"\n{SEP}")
    print("  GenAI News Platform — Database Verification")
    print(SEP)

    dm = DatabaseManager()

    # ── 1. Connection ─────────────────────────────────────────
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        check("PostgreSQL Connection", True)
    except Exception as exc:
        check("PostgreSQL Connection", False, str(exc))
        _abort()

    # ── 2. DB name + user ─────────────────────────────────────
    try:
        with get_engine().connect() as conn:
            row = conn.execute(text("SELECT current_user, current_database()")).fetchone()
        check("Authentication", True, f"user={row[0]}  database={row[1]}")
    except Exception as exc:
        check("Authentication", False, str(exc))

    # ── 3. Warehouse tables ───────────────────────────────────
    expected = [
        "raw_news", "clean_news", "news_enriched",
        "fact_topic_trends", "fact_category_trends", "fact_state_trends",
        "fact_source_coverage", "fact_entity_mentions", "fact_emerging_topics",
    ]
    try:
        df      = dm.fetch(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' ORDER BY table_name"
        )
        found   = set(df["table_name"].tolist())
        missing = [t for t in expected if t not in found]
        if missing:
            check("Warehouse Tables", False, f"Missing: {missing}")
        else:
            check("Warehouse Tables (9/9)", True, "  ".join(expected))
    except Exception as exc:
        check("Warehouse Tables", False, str(exc))

    # ── 4. Insert test row ────────────────────────────────────
    test_id = "verify_db_test_row_001"
    try:
        dm.execute(
            """
            INSERT INTO raw_news
                (article_id, title, url, source_name, published_at, ingested_at, api_source)
            VALUES
                (:id, :title, :url, :src, :pub, :ing, :api)
            ON CONFLICT (article_id) DO NOTHING
            """,
            {
                "id"   : test_id,
                "title": "DB Verify Test Article",
                "url"  : "https://verify.test/article",
                "src"  : "verify_script",
                "pub"  : datetime.now(timezone.utc),
                "ing"  : datetime.now(timezone.utc),
                "api"  : "verify",
            },
        )
        check("Insert into raw_news", True)
    except Exception as exc:
        check("Insert into raw_news", False, str(exc))

    # ── 5. Select test row ────────────────────────────────────
    try:
        row = dm.fetch_one(
            "SELECT article_id, title FROM raw_news WHERE article_id = :id",
            {"id": test_id},
        )
        if row and row["title"] == "DB Verify Test Article":
            check("Select from raw_news", True, f"article_id={row['article_id']}")
        else:
            check("Select from raw_news", False, "Row not found after insert")
    except Exception as exc:
        check("Select from raw_news", False, str(exc))

    # ── 6. Delete test row ────────────────────────────────────
    try:
        dm.execute("DELETE FROM raw_news WHERE article_id = :id", {"id": test_id})
        check("Delete test row", True, "Cleaned up successfully")
    except Exception as exc:
        check("Delete test row", False, str(exc))

    # ── 7. Pool status ────────────────────────────────────────
    try:
        stats = dm.get_pool_status()
        check(
            "Connection Pool",
            True,
            f"size={stats['pool_size']}  "
            f"checked_in={stats['checked_in']}  "
            f"checked_out={stats['checked_out']}  "
            f"overflow={stats['overflow']}",
        )
    except Exception as exc:
        check("Connection Pool", False, str(exc))

    # ── Summary ───────────────────────────────────────────────
    print(f"\n{SEP}")
    passed = sum(steps)
    total  = len(steps)
    if passed == total:
        print(f"  {PASS}  All {total} checks passed. Database is ready.\n")
        dispose_engine()
        sys.exit(0)
    else:
        print(f"  {FAIL}  {passed}/{total} checks passed. Fix the failures above.\n")
        dispose_engine()
        sys.exit(1)


def _abort() -> None:
    print(f"\n{SEP}")
    print("  Cannot connect to PostgreSQL. Aborting remaining checks.")
    print("  Check that:\n"
          "    • PostgreSQL service is running\n"
          "    • .env credentials are correct\n"
          "    • Database exists\n")
    dispose_engine()
    sys.exit(1)


if __name__ == "__main__":
    main()
