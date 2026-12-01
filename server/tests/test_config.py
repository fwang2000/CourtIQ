"""Unit tests for app.config.Settings."""
from __future__ import annotations

from app.config import Settings, get_settings


def test_defaults():
    s = Settings()
    assert s.app_name == "CourtIQ"
    assert s.environment == "development"
    assert s.database_url.startswith("sqlite:///")
    # nba_api throttle knobs exist with sane values.
    assert s.nba_api_request_delay_seconds >= 0
    assert s.nba_api_max_retries >= 0
    # Secrets default to unset (never hard-coded).
    assert s.llm_api_key is None
    assert s.frontend_origin.startswith("http")


def test_env_override(monkeypatch):
    monkeypatch.setenv("APP_NAME", "Baseline")
    monkeypatch.setenv("NBA_API_REQUEST_DELAY_SECONDS", "1.5")
    s = Settings()
    assert s.app_name == "Baseline"
    assert s.nba_api_request_delay_seconds == 1.5


def test_get_settings_is_cached():
    assert get_settings() is get_settings()
