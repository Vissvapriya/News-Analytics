"""Add project root to sys.path — call setup_path(__file__) before other project imports."""

from __future__ import annotations

import sys
from pathlib import Path


def setup_path(caller_file: str) -> Path:
    """Insert project root on sys.path based on the calling module location."""
    caller = Path(caller_file).resolve()
    if caller.parent.name == "pages":
        root = caller.parents[2]
    elif caller.parent.name == "dashboard":
        root = caller.parents[1]
    else:
        root = caller.parents[1]
    root_str = str(root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    return root
