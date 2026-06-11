"""
automation/run_fact_tables.py
------------------------------
Entry point for Windows Task Scheduler — Warehouse Fact Tables Builder.

Task Scheduler command:
    Program  : .venv\\Scripts\\python.exe
    Argument : automation\\run_fact_tables.py
    Start in : D:\\GenAI Powered News Analytics Pipeline
"""

from __future__ import annotations

import sys
import os
import traceback
from pathlib import Path

# Ensure project root is importable from any working directory
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from automation.lock import ProcessLock
from analytics.build_fact_tables import run_fact_table_pipeline
from logging_config import setup_logging, get_logger

setup_logging()
log = get_logger(__name__)

_LOCK_FILE = Path(__file__).parent.parent / "logs" / "fact_tables.lock"


def main() -> int:
    lock = ProcessLock(lock_file=_LOCK_FILE)

    if not lock.acquire():
        log.warning("Fact tables builder skipped — another instance is already running.")
        return 0

    try:
        log.info("Starting scheduled warehouse fact tables generation...")
        summary = run_fact_table_pipeline(rebuild_all=False)
        
        counts_str = ", ".join(f"{tbl}={cnt}" for tbl, cnt in summary.items())
        log.info("Fact tables generation complete. Records upserted: %s", counts_str)
        return 0
    except Exception as exc:
        log.error("Fact tables generation failed: %s\n%s", exc, traceback.format_exc())
        return 1
    finally:
        lock.release()


if __name__ == "__main__":
    sys.exit(main())
