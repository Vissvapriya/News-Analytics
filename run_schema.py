"""
Run this once to apply the full database schema.

Usage:
    python run_schema.py

Connects via psycopg2 directly — bypasses SQLAlchemy entirely so that:
  - DDL with colons in comments never triggers bind-parameter errors
  - autocommit is guaranteed at the driver level
"""
from pathlib import Path
import psycopg2
from config import get_db_settings
from logging_config import setup_logging, get_logger

setup_logging()
log = get_logger(__name__)

SQL_FILES = [
    Path("sql/create_tables.sql"),
    Path("sql/indexes.sql"),
]


def run_schema() -> None:
    s = get_db_settings()
    conn = psycopg2.connect(
        host=s.host,
        port=s.port,
        dbname=s.name,
        user=s.user,
        password=s.password,
    )
    conn.autocommit = True          # DDL must not run inside a transaction block
    cursor = conn.cursor()

    try:
        for sql_file in SQL_FILES:
            log.info("Applying %s ...", sql_file)
            sql = sql_file.read_text(encoding="utf-8")
            cursor.execute(sql)
            log.info("%s applied successfully.", sql_file)
    finally:
        cursor.close()
        conn.close()

    log.info("Schema setup complete.")


if __name__ == "__main__":
    run_schema()
