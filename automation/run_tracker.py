"""
automation/run_tracker.py
--------------------------
Writes execution records to the ingestion_runs table.

Every scheduler execution:
    1. Opens a run  → status = 'running'
    2. Completes    → status = 'success' with counts + duration
    3. On failure   → status = 'failed'  with error_message
    4. On skip      → status = 'skipped' (lock held by another process)
"""

from __future__ import annotations

import socket
import uuid
from datetime import datetime, timezone

import psycopg2

from config import get_db_settings
from logging_config import get_logger

log = get_logger(__name__)


def _get_conn():
    s = get_db_settings()
    return psycopg2.connect(
        host=s.host, port=s.port,
        dbname=s.name, user=s.user, password=s.password,
    )


class RunTracker:
    """
    Tracks a single ingestion execution in the ingestion_runs table.

    Usage:
        tracker = RunTracker()
        run_id  = tracker.start(triggered_by="scheduler")
        ...
        tracker.complete(run_id, summary)
        # or
        tracker.fail(run_id, error_message)
    """

    def start(self, triggered_by: str = "scheduler") -> str:
        """
        Insert a 'running' row and return the run_id (UUID).
        If the DB is unavailable, returns a local UUID and logs the error.
        """
        run_id = str(uuid.uuid4())
        started_at = datetime.now(timezone.utc)

        try:
            conn = _get_conn()
            conn.autocommit = True
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO ingestion_runs
                    (run_id, started_at, status, triggered_by, host_name)
                VALUES (%s, %s, 'running', %s, %s)
                """,
                (run_id, started_at, triggered_by, socket.gethostname()),
            )
            cur.close()
            conn.close()
            log.info("Run started  | run_id=%s", run_id)
        except Exception as exc:
            log.error("RunTracker.start failed (non-fatal): %s", exc)

        return run_id

    def complete(self, run_id: str, summary: dict) -> None:
        """Update the run row with success status and ingestion counts."""
        finished_at = datetime.now(timezone.utc)
        try:
            conn = _get_conn()
            conn.autocommit = True
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE ingestion_runs SET
                    finished_at    = %s,
                    status         = 'success',
                    newsapi_count  = %s,
                    gnews_count    = %s,
                    newsdata_count = %s,
                    total_fetched  = %s,
                    total_inserted = %s,
                    duration_s     = %s
                WHERE run_id = %s
                """,
                (
                    finished_at,
                    summary.get("newsapi",   0),
                    summary.get("gnews",     0),
                    summary.get("newsdata",  0),
                    summary.get("total_raw", 0),
                    summary.get("inserted",  0),
                    summary.get("duration_s", 0),
                    run_id,
                ),
            )
            cur.close()
            conn.close()
            log.info(
                "Run complete | run_id=%s | inserted=%d | duration=%.2fs",
                run_id, summary.get("inserted", 0), summary.get("duration_s", 0),
            )
        except Exception as exc:
            log.error("RunTracker.complete failed (non-fatal): %s", exc)

    def fail(self, run_id: str, error: str) -> None:
        """Update the run row with failed status and error message."""
        finished_at = datetime.now(timezone.utc)
        try:
            conn = _get_conn()
            conn.autocommit = True
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE ingestion_runs SET
                    finished_at   = %s,
                    status        = 'failed',
                    error_message = %s
                WHERE run_id = %s
                """,
                (finished_at, str(error)[:2000], run_id),
            )
            cur.close()
            conn.close()
            log.error("Run failed   | run_id=%s | error=%s", run_id, error)
        except Exception as exc:
            log.error("RunTracker.fail failed (non-fatal): %s", exc)

    def skip(self, triggered_by: str = "scheduler") -> None:
        """Insert a 'skipped' row — used when the lock is held."""
        run_id     = str(uuid.uuid4())
        started_at = datetime.now(timezone.utc)
        try:
            conn = _get_conn()
            conn.autocommit = True
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO ingestion_runs
                    (run_id, started_at, finished_at, status,
                     triggered_by, host_name, error_message)
                VALUES (%s, %s, %s, 'skipped', %s, %s,
                        'Previous run still in progress')
                """,
                (run_id, started_at, started_at,
                 triggered_by, socket.gethostname()),
            )
            cur.close()
            conn.close()
            log.info("Run skipped  | run_id=%s (lock held)", run_id)
        except Exception as exc:
            log.error("RunTracker.skip failed (non-fatal): %s", exc)
