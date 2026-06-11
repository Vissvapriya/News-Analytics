"""
automation/run_enrichment.py
-----------------------------
Entry point for Windows Task Scheduler — NLP Enrichment Pipeline.

Task Scheduler command:
    Program  : .venv\\Scripts\\python.exe
    Argument : automation\\run_enrichment.py
    Start in : D:\\GenAI Powered News Analytics Pipeline
"""

from __future__ import annotations

import sys
import os
import traceback
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from automation.lock import ProcessLock
from transformation.enrich_news import run_enrichment
from logging_config import setup_logging, get_logger

setup_logging()
log = get_logger(__name__)

_ENRICH_LOCK_FILE = Path(__file__).parent.parent / "logs" / "enrichment.lock"


def main() -> int:
    lock = ProcessLock(lock_file=_ENRICH_LOCK_FILE)

    if not lock.acquire():
        log.warning("Enrichment skipped — another instance is already running.")
        return 0

    try:
        log.info("Starting scheduled NLP enrichment run ...")
        summary = run_enrichment()
        log.info(
            "Enrichment complete. processed=%d inserted=%d failed=%d",
            summary["total_processed"],
            summary["total_inserted"],
            summary["total_failed"],
        )
        return 0
    except Exception as exc:
        log.error("Enrichment run failed: %s\n%s", exc, traceback.format_exc())
        return 1
    finally:
        lock.release()


if __name__ == "__main__":
    sys.exit(main())
