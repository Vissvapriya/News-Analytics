"""
Launch the Streamlit analytics dashboard.

Usage (from project root):
    python automation/run_dashboard.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_APP = ROOT / "dashboard" / "app.py"


def main() -> int:
    if not DASHBOARD_APP.exists():
        print(f"Dashboard not found: {DASHBOARD_APP}", file=sys.stderr)
        return 1

    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")

    # Always use the venv/interpreter that launched this script
    python_exe = sys.executable
    try:
        import streamlit  # noqa: F401
    except ImportError:
        print(
            "ERROR: streamlit is not installed in this Python environment.\n"
            f"  Interpreter: {python_exe}\n"
            "  Fix: pip install -r requirements.txt\n"
            "  Make sure your virtual environment is activated first:\n"
            "    .venv\\Scripts\\activate",
            file=sys.stderr,
        )
        return 1

    cmd = [
        python_exe,
        "-m",
        "streamlit",
        "run",
        str(ROOT / "streamlit_app.py"),
        "--server.headless",
        "true",
    ]
    print("Starting Streamlit dashboard…")
    print(f"  Python: {python_exe}")
    print(f"  App: {ROOT / 'streamlit_app.py'}")
    return subprocess.call(cmd, cwd=str(ROOT), env=env)


if __name__ == "__main__":
    raise SystemExit(main())
