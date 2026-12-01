"""Shared pytest fixtures for the CourtIQ backend test suite.

Harness conventions:
- Pure/unit tests run by default and touch no network.
- Tests that reach stats.nba.com are marked ``@pytest.mark.network`` and are
  DESELECTED by default (see pyproject addopts). Run them explicitly on a
  residential network with:  pytest -m network
- M1b will add a ``db`` fixture here (a tmp-path SQLite built from schema.sql)
  so DAL/endpoint tests get an isolated, disposable cache.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app as fastapi_app


@pytest.fixture
def client() -> TestClient:
    """A FastAPI TestClient bound to the app."""
    return TestClient(fastapi_app)


@pytest.fixture
def settings() -> Settings:
    """A fresh Settings instance (not the lru_cached singleton)."""
    return Settings()
