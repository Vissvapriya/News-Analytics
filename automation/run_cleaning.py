"""
automation/run_cleaning.py
---------------------------
Entry point for Windows Task Scheduler — Cleaning Pipeline.

Responsibilities:
    1. Acquire process lock  -> skip if already running
    2. Execute cleaning      -> transformation/clean_news.py
    3. Release process lock
    4. Exit 0 (success) or 1 (failure)

Task Scheduler command:
    Program  : .venv\\Scripts\\python.exe
    Argument : automation\\run_cleaning.py
    Start in : D:\\GenAI Powered News Analytics Pipeline
"""

from __future__ import annotations

import sys
import os
import traceback
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from automation.lock import ProcessLock
from transformation.clean_news import run_cleaning
from logging_config import setup_logging, get_logger

setup_logging()
log = get_logger(__name__)

# Dedicated lock so cleaning and ingestion locks never collide
_CLEAN_LOCK_FILE = Path(__file__).parent.parent / "logs" / "cleaning.lock"


def main() -> int:
    lock = ProcessLock(lock_file=_CLEAN_LOCK_FILE)

    if not lock.acquire():
        log.warning("Cleaning skipped — another cleaning instance is already running.")
        return 0

    try:
        log.info("Starting scheduled cleaning run ...")
        metrics = run_cleaning()
        log.info(
            "Cleaning complete. %d records written. Success rate: %.1f%%",
            metrics.clean_record_count,
            metrics.success_rate_percentage,
        )
        return 0

    except Exception as exc:
        log.error("Cleaning run failed: %s\n%s", exc, traceback.format_exc())
        return 1

    finally:
        lock.release()


if __name__ == "__main__":
    sys.exit(main())
