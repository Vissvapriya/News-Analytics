"""
Convenience Streamlit entry point at project root.

Usage:
    streamlit run streamlit_app.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_app_path = ROOT / "dashboard" / "app.py"
_spec = importlib.util.spec_from_file_location("dashboard_app", _app_path)
_module = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(_module)
