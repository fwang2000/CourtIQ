"""SQLite connection + schema init for the CourtIQ cache.

Stdlib sqlite3 (no ORM). The DAL is the only layer that speaks SQL, so a later
Postgres move touches only this module + the DAL.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from app.config import get_settings

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def db_path() -> Path:
    """Filesystem path from the sqlite:/// URL in settings."""
    url = get_settings().database_url
    if url.startswith("sqlite:///"):
        return Path(url[len("sqlite:///"):])
    raise ValueError(f"Unsupported database_url for sqlite backend: {url!r}")


def get_connection() -> sqlite3.Connection:
    """A connection with row access by name and FK enforcement on."""
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(conn: sqlite3.Connection | None = None) -> None:
    """Create tables/views from schema.sql (idempotent)."""
    own = conn is None
    conn = conn or get_connection()
    try:
        conn.executescript(SCHEMA_PATH.read_text())
        conn.commit()
    finally:
        if own:
            conn.close()
