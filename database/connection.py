"""
database/connection.py
----------------------
Singleton SQLAlchemy engine and session factory.

All other modules import from here — never construct their own engine.
Engine is lazy-initialised on first call so that importing the package
does not require a live database connection.
"""

from __future__ import annotations

import threading
from typing import Optional

"""
Delay importing SQLAlchemy until a DB operation is attempted. This prevents
import-time ModuleNotFoundError for environments where optional DB
dependencies (sqlalchemy, psycopg2) are not installed — streamlit pages
can be imported and rendered without a database connection. If a DB
call is made without SQLAlchemy available, raise a clear RuntimeError.
"""

_SQLALCHEMY_AVAILABLE = True
try:
    from sqlalchemy import create_engine, Engine, event, text
    from sqlalchemy.orm import sessionmaker, Session
    from sqlalchemy.pool import QueuePool
except Exception:  # ImportError or other issues
    _SQLALCHEMY_AVAILABLE = False

from config import DatabaseSettings, get_db_settings
from logging_config import get_logger

log = get_logger(__name__)

# ── module-level singletons ────────────────────────────────────────────────────
_engine: Optional[Engine] = None
_session_factory: Optional[sessionmaker] = None
_lock = threading.Lock()


# ── pool configuration constants ──────────────────────────────────────────────
_POOL_SIZE = 5          # persistent connections kept open
_MAX_OVERFLOW = 10      # extra connections allowed under peak load
_POOL_TIMEOUT = 30      # seconds to wait for a connection from the pool
_POOL_RECYCLE = 1800    # recycle connections after 30 min (avoids stale TCP)
_CONNECT_TIMEOUT = 10   # seconds for the initial TCP handshake


def _build_engine(settings: DatabaseSettings) -> Engine:
    """Construct and configure the SQLAlchemy engine."""
    if not _SQLALCHEMY_AVAILABLE:
        raise RuntimeError("SQLAlchemy is not installed; cannot build engine.")

    connect_args = {"connect_timeout": _CONNECT_TIMEOUT}

    engine = create_engine(
        settings.url,
        poolclass=QueuePool,
        pool_size=_POOL_SIZE,
        max_overflow=_MAX_OVERFLOW,
        pool_timeout=_POOL_TIMEOUT,
        pool_recycle=_POOL_RECYCLE,
        pool_pre_ping=True,
        connect_args=connect_args,
        echo=False,
    )

    # Log every checkout/checkin in DEBUG builds for pool diagnostics
    @event.listens_for(engine, "connect")
    def on_connect(dbapi_conn, connection_record):  # noqa: ARG001
        log.debug("New database connection established.")

    @event.listens_for(engine, "checkout")
    def on_checkout(dbapi_conn, connection_record, connection_proxy):  # noqa: ARG001
        log.debug("Connection checked out from pool.")

    return engine


def get_engine() -> Engine:
    """
    Return the singleton Engine, creating it on first call.

    Thread-safe via a module-level lock.
    Raises RuntimeError with a clear message if the DB is unreachable.
    """
    global _engine
    if _engine is not None:
        return _engine

    with _lock:
        if _engine is not None:          # re-check after acquiring lock
            return _engine

        if not _SQLALCHEMY_AVAILABLE:
            raise RuntimeError("SQLAlchemy is not installed; database operations are unavailable.")

        settings = get_db_settings()
        log.info(
            "Initialising database engine -> %s:%s/%s",
            settings.host, settings.port, settings.name,
        )

        try:
            engine = _build_engine(settings)
            # Eagerly test the connection so we fail fast on bad credentials
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            _engine = engine
            log.info("Database engine initialised successfully.")
        except Exception as exc:
            log.error("Failed to initialise database engine: %s", exc)
            raise RuntimeError(f"Database connection failed: {exc}") from exc

    return _engine


def get_session_factory() -> sessionmaker:
    """Return the singleton session factory bound to the singleton engine."""
    global _session_factory
    if not _SQLALCHEMY_AVAILABLE:
        raise RuntimeError("SQLAlchemy is not installed; cannot create session factory.")

    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_session() -> Session:
    """Return a new Session.  Caller is responsible for closing it."""
    return get_session_factory()()


def dispose_engine() -> None:
    """Close all pooled connections.  Call during application shutdown."""
    global _engine, _session_factory
    if _engine:
        _engine.dispose()
        log.info("Database engine disposed — all connections closed.")
    _engine = None
    _session_factory = None
