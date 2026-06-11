"""
automation/lock.py
------------------
File-based process lock to prevent duplicate concurrent execution.

How it works:
    - On acquire: writes current PID to a .lock file
    - On check: reads the PID and verifies the process is still alive
    - Stale locks (dead PID) are automatically cleared
    - On release: deletes the .lock file

Usage:
    lock = ProcessLock()
    if not lock.acquire():
        sys.exit(0)   # already running
    try:
        ...
    finally:
        lock.release()
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from logging_config import get_logger

log = get_logger(__name__)

_LOCK_FILE = Path(__file__).parent.parent / "logs" / "ingestion.lock"


class ProcessLock:
    """File-based lock scoped to a single lock file path."""

    def __init__(self, lock_file: Path = _LOCK_FILE) -> None:
        self.lock_file = lock_file
        self.lock_file.parent.mkdir(parents=True, exist_ok=True)

    def _is_pid_alive(self, pid: int) -> bool:
        """Return True if a process with the given PID is running."""
        try:
            os.kill(pid, 0)   # signal 0 = existence check only
            return True
        except (ProcessLookupError, PermissionError):
            return False
        except OSError:
            return False

    def _read_pid(self) -> int | None:
        """Read PID from lock file. Returns None if file missing or corrupt."""
        try:
            return int(self.lock_file.read_text().strip())
        except Exception:
            return None

    def is_locked(self) -> bool:
        """
        Return True if a live process holds the lock.
        Automatically clears stale locks from dead processes.
        """
        if not self.lock_file.exists():
            return False

        pid = self._read_pid()
        if pid is None:
            self.lock_file.unlink(missing_ok=True)
            return False

        if self._is_pid_alive(pid):
            return True

        # Stale lock — process is dead
        log.warning("Clearing stale lock file (PID %d no longer running).", pid)
        self.lock_file.unlink(missing_ok=True)
        return False

    def acquire(self) -> bool:
        """
        Attempt to acquire the lock.

        Returns True if acquired, False if another process holds it.
        """
        if self.is_locked():
            pid = self._read_pid()
            log.warning(
                "Ingestion already running (PID %s). Skipping this execution.", pid
            )
            return False

        self.lock_file.write_text(str(os.getpid()))
        log.debug("Lock acquired (PID %d).", os.getpid())
        return True

    def release(self) -> None:
        """Release the lock by deleting the lock file."""
        try:
            self.lock_file.unlink(missing_ok=True)
            log.debug("Lock released.")
        except Exception as exc:
            log.warning("Failed to release lock: %s", exc)
