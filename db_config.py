"""
db_config.py  (project root)
-----------------------------
Backwards-compatibility shim for run_schema.py and root-level scripts.
All new code should import from `database` directly.
"""

from database.connection import get_engine, get_session_factory, get_session, dispose_engine
from database.models import Base
from sqlalchemy import text


def get_db():
    db = get_session()
    try:
        yield db
    finally:
        db.close()


def test_connection() -> bool:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        print(f"Database connection failed: {exc}")
        return False


# Lazy properties — only resolved when accessed
def _get_engine():
    return get_engine()


def _get_session_local():
    return get_session_factory()
