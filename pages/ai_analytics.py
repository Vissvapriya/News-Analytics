"""Shim: forces re-execution of the real page module on every Streamlit rerun."""
import importlib.util, sys
from pathlib import Path

_root = Path(__file__).resolve().parents[1]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

_page = _root / "dashboard" / "pages" / "ai_analytics.py"
_spec = importlib.util.spec_from_file_location("_page_ai_analytics", _page)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
