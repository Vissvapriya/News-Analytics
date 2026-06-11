"""
database/database_manager.py
-----------------------------
Centralised data-access layer.

Every future module (ingestion, cleaning, NLP, analytics, GenAI)
interacts with PostgreSQL exclusively through this class.

Usage
-----
    from database.database_manager import DatabaseManager

    dm = DatabaseManager()

    df   = dm.fetch("SELECT * FROM raw_news LIMIT 10")
    rows = dm.execute("UPDATE clean_news SET category = %s WHERE ...", ["politics"])
    dm.bulk_insert("raw_news", records)          # list[dict]
    dm.upsert("fact_topic_trends", records, conflict_cols=["trend_date","topic_cluster"])
"""

from __future__ import annotations

import traceback
from contextlib import contextmanager
from typing import Any, Generator, Optional

import pandas as pd
from database.connection import get_engine, get_session
from logging_config import get_logger

log = get_logger(__name__)


class DatabaseManager:
    """
    Stateless query executor.

    Every public method acquires a connection from the pool, does its work,
    and returns the connection to the pool — no long-lived handles are held.
    """

    # ── context manager ───────────────────────────────────────────────────────

    @contextmanager
    def _session_scope(self) -> Generator[Any, None, None]:
        """Yield a transactional session; commit on success, rollback on error."""
        session = get_session()
        try:
            yield session
            session.commit()
        except Exception as exc:
            session.rollback()
            log.error("Transaction rolled back due to error: %s", exc)
            log.debug(traceback.format_exc())
            raise
        finally:
            session.close()

    # ── read operations ───────────────────────────────────────────────────────

    def fetch(
        self,
        query: str,
        params: Optional[dict] = None,
    ) -> pd.DataFrame:
        """
        Execute a SELECT query and return results as a DataFrame.

        Parameters
        ----------
        query  : Raw SQL string (use :param_name placeholders for safety)
        params : Dict of bind parameters, e.g. {"state": "Maharashtra"}

        Returns
        -------
        pd.DataFrame  (empty DataFrame if no rows)
        """
        params = params or {}
        log.debug("Executing fetch query: %.120s", query.strip())
        try:
            from sqlalchemy import text

            with get_engine().connect() as conn:
                result = conn.execute(text(query), params)
                rows = result.fetchall()
                columns = list(result.keys())
                df = pd.DataFrame(rows, columns=columns)
            log.debug("Fetch returned %d rows.", len(df))
            return df
        except Exception as exc:
            log.error("Fetch query failed: %s", exc)
            raise

    def fetch_one(
        self,
        query: str,
        params: Optional[dict] = None,
    ) -> Optional[dict]:
        """Execute a SELECT and return the first row as a dict, or None."""
        df = self.fetch(query, params)
        if df.empty:
            return None
        return df.iloc[0].to_dict()

    # ── write operations ──────────────────────────────────────────────────────

    def execute(
        self,
        query: str,
        params: Optional[dict] = None,
    ) -> int:
        """
        Execute a non-SELECT statement (INSERT / UPDATE / DELETE).

        Returns
        -------
        int  row count affected
        """
        params = params or {}
        log.debug("Executing write query: %.120s", query.strip())
        try:
            from sqlalchemy import text

            with self._session_scope() as session:
                result = session.execute(text(query), params)
                return result.rowcount
        except Exception as exc:
            log.error("Execute query failed: %s", exc)
            raise

    def execute_many(
        self,
        query: str,
        params_list: list[dict],
    ) -> int:
        """
        Execute the same parameterised statement for each dict in params_list.

        Used for small-to-medium batches where bulk_insert cannot be used
        (e.g. UPDATE statements).

        Returns total rows affected.
        """
        if not params_list:
            return 0
        total = 0
        log.debug("execute_many: %d statements", len(params_list))
        try:
            from sqlalchemy import text

            with self._session_scope() as session:
                for params in params_list:
                    result = session.execute(text(query), params)
                    total += result.rowcount
            return total
        except Exception as exc:
            log.error("execute_many failed: %s", exc)
            raise

    # ── bulk insert ───────────────────────────────────────────────────────────

    def bulk_insert(
        self,
        table: str,
        records: list[dict],
        batch_size: int = 500,
    ) -> int:
        """
        Insert a list of dicts into *table* in batches.

        Columns are derived from the keys of the first record.
        Uses raw psycopg2 executemany for maximum throughput.

        Returns
        -------
        int  total rows inserted
        """
        if not records:
            log.warning("bulk_insert called with empty records list.")
            return 0

        columns = list(records[0].keys())
        placeholders = ", ".join(f":{c}" for c in columns)
        col_list = ", ".join(columns)
        insert_sql = f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})"

        total = 0
        for i in range(0, len(records), batch_size):
            batch = records[i : i + batch_size]
            try:
                from sqlalchemy import text

                with self._session_scope() as session:
                    session.execute(text(insert_sql), batch)
                total += len(batch)
                log.debug("bulk_insert: inserted batch %d rows into %s.", len(batch), table)
            except Exception as exc:
                log.error(
                    "bulk_insert failed on batch starting at index %d: %s", i, exc
                )
                raise

        log.info("bulk_insert: %d total rows inserted into %s.", total, table)
        return total

    def upsert(
        self,
        table: str,
        records: list[dict],
        conflict_cols: list[str],
        batch_size: int = 500,
    ) -> int:
        """
        INSERT … ON CONFLICT (conflict_cols) DO UPDATE SET …

        Used by all fact-table builders so re-runs are idempotent.

        Returns
        -------
        int  total rows upserted
        """
        if not records:
            return 0

        columns = list(records[0].keys())
        col_list = ", ".join(columns)
        placeholders = ", ".join(f":{c}" for c in columns)
        conflict_target = ", ".join(conflict_cols)
        update_set = ", ".join(
            f"{c} = EXCLUDED.{c}"
            for c in columns
            if c not in conflict_cols
        )

        sql = (
            f"INSERT INTO {table} ({col_list}) VALUES ({placeholders}) "
            f"ON CONFLICT ({conflict_target}) DO UPDATE SET {update_set}"
        )

        total = 0
        for i in range(0, len(records), batch_size):
            batch = records[i : i + batch_size]
            try:
                from sqlalchemy import text

                with self._session_scope() as session:
                    session.execute(text(sql), batch)
                total += len(batch)
            except Exception as exc:
                log.error("upsert failed on batch at index %d: %s", i, exc)
                raise

        log.info("upsert: %d rows upserted into %s.", total, table)
        return total

    # ── transaction helper ────────────────────────────────────────────────────

    def run_in_transaction(self, operations: list[tuple[str, dict]]) -> None:
        """
        Execute multiple (query, params) pairs inside a single transaction.

        All succeed or all roll back together.

        Parameters
        ----------
        operations : list of (sql_string, params_dict)
        """
        log.debug("run_in_transaction: %d operations.", len(operations))
        try:
            from sqlalchemy import text

            with self._session_scope() as session:
                for query, params in operations:
                    session.execute(text(query), params or {})
        except Exception as exc:
            log.error("Transaction failed: %s", exc)
            raise

    # ── utility ───────────────────────────────────────────────────────────────

    def table_exists(self, table_name: str) -> bool:
        """Return True if *table_name* exists in the public schema."""
        row = self.fetch_one(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name = :t",
            {"t": table_name},
        )
        return row is not None

    def row_count(self, table_name: str) -> int:
        """Return the approximate row count for *table_name*."""
        result = self.fetch_one(f"SELECT COUNT(*) AS cnt FROM {table_name}")  # noqa: S608
        return int(result["cnt"]) if result else 0

    def get_pool_status(self) -> dict:
        """Return current connection pool statistics."""
        pool = get_engine().pool
        return {
            "pool_size": pool.size(),
            "checked_in": pool.checkedin(),
            "checked_out": pool.checkedout(),
            "overflow": pool.overflow(),
        }
