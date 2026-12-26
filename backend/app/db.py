"""Engine and session handling. Call init_db() once at boot or in tests."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .config import load_settings
from .models import Base

_engine: Engine | None = None
_session_factory: sessionmaker | None = None


def init_db(url: str | None = None) -> Engine:
    """Create the engine and the tables. Safe to call again with a new URL (tests)."""
    global _engine, _session_factory
    settings = load_settings()
    if url is None:
        url = settings.db_url
        settings.ensure_dirs()

    connect_args: dict = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        if url.startswith("sqlite:///"):
            Path(url[len("sqlite:///"):]).parent.mkdir(parents=True, exist_ok=True)

    _engine = create_engine(url, future=True, connect_args=connect_args)

    if url.startswith("sqlite"):

        @event.listens_for(_engine, "connect")
        def _fk_on(dbapi_conn, _record):  # pragma: no cover - driver hook
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    Base.metadata.create_all(_engine)
    _session_factory = sessionmaker(bind=_engine, expire_on_commit=False, future=True)
    return _engine


def session() -> Session:
    if _session_factory is None:
        init_db()
    assert _session_factory is not None
    return _session_factory()


def get_db():
    db = session()
    try:
        yield db
    finally:
        db.close()
