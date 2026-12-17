"""Shared pytest fixtures for the CourtIQ backend test suite.

Harness conventions:
- Pure/unit tests run by default and touch no network.
- Tests that reach stats.nba.com are marked ``@pytest.mark.network`` and are
  DESELECTED by default (see pyproject addopts). Run them explicitly on a
  residential network with:  pytest -m network
- ``db`` gives an isolated, disposable SQLite built from schema.sql.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import connection as db_connection
from app.main import app as fastapi_app


@pytest.fixture
def client() -> TestClient:
    """A FastAPI TestClient bound to the app."""
    return TestClient(fastapi_app)


@pytest.fixture
def settings() -> Settings:
    """A fresh Settings instance (not the lru_cached singleton)."""
    return Settings()


@pytest.fixture
def db(tmp_path, monkeypatch) -> Iterator[sqlite3.Connection]:
    """An isolated SQLite cache (tmp file) with the schema applied."""
    path = tmp_path / "courtiq-test.db"
    monkeypatch.setattr(db_connection, "db_path", lambda: path)
    conn = db_connection.get_connection()
    db_connection.init_db(conn)
    yield conn
    conn.close()
