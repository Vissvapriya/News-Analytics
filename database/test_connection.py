"""
database/test_connection.py
----------------------------
Validates the full database infrastructure before Stage 3 begins.

Run:
    python database/test_connection.py

Expected output (all passing):
    ─────────────────────────────────────────────
     Database Infrastructure Test Suite
    ─────────────────────────────────────────────
    ✓ Database Reachable
    ✓ Authentication Successful
    ✓ Read Test Passed
    ✓ Write Test Passed
    ✓ Connection Pool Validated
    ─────────────────────────────────────────────
    All 5 tests passed. Infrastructure ready for Stage 3.
"""

from __future__ import annotations

import os
import sys

# Ensure project root is on sys.path when running from any directory
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import text

from database.connection import get_engine, get_session, dispose_engine
from database.database_manager import DatabaseManager
from logging_config import setup_logging, get_logger

setup_logging()
log = get_logger(__name__)

PASS = "[PASS]"
FAIL = "[FAIL]"
SEP  = "-" * 45

_results: list[tuple[str, bool, str]] = []


def _record(label: str, passed: bool, detail: str = "") -> None:
    _results.append((label, passed, detail))
    icon = PASS if passed else FAIL
    line = f"{icon} {label}"
    if detail:
        line += f"  [{detail}]"
    print(line)


# ── Test 1: Database Reachable ────────────────────────────────────────────────

def test_reachable() -> None:
    label = "Database Reachable"
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        _record(label, True)
    except Exception as exc:
        _record(label, False, str(exc))


# ── Test 2: Authentication Successful ────────────────────────────────────────

def test_authentication() -> None:
    label = "Authentication Successful"
    try:
        with get_engine().connect() as conn:
            row = conn.execute(text("SELECT current_user, current_database()")).fetchone()
        _record(label, True, f"user={row[0]}, db={row[1]}")
    except Exception as exc:
        _record(label, False, str(exc))


# ── Test 3: Read Test — verify all 9 warehouse tables exist ──────────────────

def test_read() -> None:
    label = "Read Test Passed"
    expected = [
        "raw_news", "clean_news", "news_enriched",
        "fact_topic_trends", "fact_category_trends", "fact_state_trends",
        "fact_source_coverage", "fact_entity_mentions", "fact_emerging_topics",
    ]
    try:
        dm = DatabaseManager()
        df = dm.fetch(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' ORDER BY table_name"
        )
        found   = set(df["table_name"].tolist())
        missing = [t for t in expected if t not in found]
        if missing:
            _record(label, False, f"Missing tables: {missing}")
        else:
            _record(label, True, f"{len(expected)} warehouse tables confirmed")
    except Exception as exc:
        _record(label, False, str(exc))


# ── Test 4: Write Test ────────────────────────────────────────────────────────

def test_write() -> None:
    label = "Write Test Passed"
    session = get_session()
    try:
        session.execute(text("CREATE TEMP TABLE _infra_test (id SERIAL, value TEXT)"))
        session.execute(text("INSERT INTO _infra_test (value) VALUES (:v)"), {"v": "ok"})
        row = session.execute(text("SELECT value FROM _infra_test")).fetchone()
        session.execute(text("DROP TABLE _infra_test"))
        session.commit()
        if row and row[0] == "ok":
            _record(label, True, "temp insert → read → drop OK")
        else:
            _record(label, False, "value mismatch after insert")
    except Exception as exc:
        session.rollback()
        _record(label, False, str(exc))
    finally:
        session.close()


# ── Test 5: Connection Pool Validated ────────────────────────────────────────

def test_pool() -> None:
    label = "Connection Pool Validated"
    try:
        stats = DatabaseManager().get_pool_status()
        _record(
            label, True,
            f"size={stats['pool_size']}, in={stats['checked_in']}, "
            f"out={stats['checked_out']}, overflow={stats['overflow']}"
        )
    except Exception as exc:
        _record(label, False, str(exc))


# ── Runner ────────────────────────────────────────────────────────────────────

def main() -> None:
    print(SEP)
    print(" Database Infrastructure Test Suite")
    print(SEP)

    test_reachable()
    test_authentication()
    test_read()
    test_write()
    test_pool()

    print(SEP)

    passed = sum(1 for _, ok, _ in _results if ok)
    total  = len(_results)

    if passed == total:
        print(f"All {total} tests passed. Infrastructure ready for Stage 3.")
        exit_code = 0
    else:
        failed = [label for label, ok, _ in _results if not ok]
        print(f"{passed}/{total} tests passed.  Failed: {failed}")
        exit_code = 1

    dispose_engine()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
