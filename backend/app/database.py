"""SQLAlchemy database engine, session factory, Base declarative class, and safe migrations."""

from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


def _build_engine():
    settings = get_settings()
    connect_args = {}
    if settings.database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    eng = create_engine(settings.database_url, connect_args=connect_args, future=True)

    if settings.database_url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return eng


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _apply_safe_sqlite_migrations() -> None:
    """Safely add V2 columns on existing SQLite installations without data loss."""
    inspector = inspect(engine)
    if "audit_logs" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("audit_logs")}
        with engine.begin() as conn:
            if "prev_hash" not in cols:
                conn.execute(text("ALTER TABLE audit_logs ADD COLUMN prev_hash VARCHAR(64) NOT NULL DEFAULT 'GENESIS'"))
            if "record_hash" not in cols:
                conn.execute(text("ALTER TABLE audit_logs ADD COLUMN record_hash VARCHAR(64) NOT NULL DEFAULT ''"))


def init_db() -> None:
    # Ensure all models are imported before creating tables
    from . import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _apply_safe_sqlite_migrations()
