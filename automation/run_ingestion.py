"""
automation/run_ingestion.py
----------------------------
Entry point for Windows Task Scheduler.

Responsibilities:
    1. Acquire process lock  -> skip if already running
    2. Record run start      -> ingestion_runs (status=running)
    3. Execute ingestion     -> ingestion/ingest_news.py
    4. Record run result     -> ingestion_runs (status=success|failed)
    5. Release process lock
    6. Exit with code 0 (success) or 1 (failure)

Task Scheduler command:
    Program : C:\\path\\to\\project\\.venv\\Scripts\\python.exe
    Arguments: C:\\path\\to\\project\\automation\\run_ingestion.py
    Start in : C:\\path\\to\\project
"""

from __future__ import annotations

import sys
import os
import traceback

# Ensure project root is importable from any working directory
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from automation.lock import ProcessLock
from automation.run_tracker import RunTracker
from ingestion.ingest_news import run_ingestion
from logging_config import setup_logging, get_logger

# ── logging ───────────────────────────────────────────────────────────────────
# Ingestion gets its own rotating log file separate from app.log
import logging
import logging.handlers
from pathlib import Path

LOGS_DIR = Path(__file__).parent.parent / "logs"
LOGS_DIR.mkdir(exist_ok=True)

setup_logging()

# Add a dedicated ingestion log handler
_ingestion_handler = logging.handlers.RotatingFileHandler(
    filename=str(LOGS_DIR / "ingestion.log"),
    maxBytes=10 * 1024 * 1024,   # 10 MB
    backupCount=7,
    encoding="utf-8",
)
_ingestion_handler.setFormatter(logging.Formatter(
    "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
))
logging.getLogger().addHandler(_ingestion_handler)

log = get_logger(__name__)

# ── constants ─────────────────────────────────────────────────────────────────
TRIGGERED_BY = "scheduler"


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> int:
    lock    = ProcessLock()
    tracker = RunTracker()

    # ── duplicate execution guard ─────────────────────────────────────────────
    if not lock.acquire():
        tracker.skip(triggered_by=TRIGGERED_BY)
        log.warning("Execution skipped — another instance is already running.")
        return 0   # not an error — scheduler should not retry

    run_id = tracker.start(triggered_by=TRIGGERED_BY)

    try:
        log.info("Starting scheduled ingestion run ...")
        summary = run_ingestion()
        tracker.complete(run_id, summary)
        return 0

    except Exception as exc:
        error_msg = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
        log.error("Ingestion run failed: %s", exc)
        tracker.fail(run_id, error_msg)
        return 1

    finally:
        lock.release()


if __name__ == "__main__":
    sys.exit(main())
