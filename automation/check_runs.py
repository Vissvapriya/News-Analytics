"""
automation/check_runs.py
-------------------------
CLI monitor — shows ingestion execution history from ingestion_runs.

Run:
    python automation/check_runs.py           # last 10 runs
    python automation/check_runs.py --limit 25
    python automation/check_runs.py --status failed
    python automation/check_runs.py --today
"""

from __future__ import annotations

import argparse
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.database_manager import DatabaseManager
from logging_config import setup_logging

setup_logging()


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Show ingestion run history")
    p.add_argument("--limit",  type=int, default=10,  help="Number of runs to show")
    p.add_argument("--status", type=str, default=None,
                   choices=["running", "success", "failed", "skipped"],
                   help="Filter by status")
    p.add_argument("--today",  action="store_true", help="Show only today's runs")
    return p.parse_args()


def main() -> None:
    args = _parse_args()
    dm   = DatabaseManager()

    SEP = "-" * 60

    # ── run history ───────────────────────────────────────────
    where_clauses = []
    params: dict  = {}

    if args.status:
        where_clauses.append("status = :status")
        params["status"] = args.status

    if args.today:
        where_clauses.append("started_at::date = CURRENT_DATE")

    where = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    params["limit"] = args.limit

    query = f"""
        SELECT
            run_id,
            started_at AT TIME ZONE 'UTC' AS started_at,
            status,
            triggered_by,
            newsapi_count,
            gnews_count,
            newsdata_count,
            total_inserted,
            duration_s,
            error_message
        FROM ingestion_runs
        {where}
        ORDER BY started_at DESC
        LIMIT :limit
    """

    df = dm.fetch(query, params)

    print(f"\n{SEP}")
    print("  Ingestion Run History")
    print(SEP)

    if df.empty:
        print("  No runs found.")
        print(SEP)
        return

    # ── summary stats ─────────────────────────────────────────
    stats = dm.fetch_one(
        """
        SELECT
            COUNT(*)                                   AS total_runs,
            SUM(CASE WHEN status='success' THEN 1 END) AS successful,
            SUM(CASE WHEN status='failed'  THEN 1 END) AS failed,
            SUM(CASE WHEN status='skipped' THEN 1 END) AS skipped,
            SUM(total_inserted)                        AS total_articles,
            MAX(started_at) AT TIME ZONE 'UTC'         AS last_run
        FROM ingestion_runs
        """
    )

    if stats:
        print(f"  Total runs     : {stats['total_runs']}")
        print(f"  Successful     : {stats['successful'] or 0}")
        print(f"  Failed         : {stats['failed'] or 0}")
        print(f"  Skipped        : {stats['skipped'] or 0}")
        print(f"  Total articles : {stats['total_articles'] or 0}")
        print(f"  Last run       : {stats['last_run']}")

    print(f"\n{SEP}")
    print(f"  Recent runs (limit={args.limit})")
    print(SEP)

    for _, row in df.iterrows():
        status_label = {
            "success": "[OK]    ",
            "failed" : "[FAIL]  ",
            "running": "[RUN]   ",
            "skipped": "[SKIP]  ",
        }.get(row["status"], "[?]     ")

        print(f"  {status_label} {row['started_at']}  |  "
              f"newsapi={row['newsapi_count']}  "
              f"gnews={row['gnews_count']}  "
              f"newsdata={row['newsdata_count']}  "
              f"inserted={row['total_inserted']}  "
              f"duration={row['duration_s']}s")

        if row["error_message"]:
            # Print only the first line of the error
            first_line = str(row["error_message"]).splitlines()[0]
            print(f"           ERROR: {first_line}")

    print(SEP)


if __name__ == "__main__":
    main()
