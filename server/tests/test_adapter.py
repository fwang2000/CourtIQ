"""Tests for the nba_api source adapter.

Pure-logic tests (import hygiene + throttle timing) run by default; the live fetch
is network-marked and deselected unless `pytest -m network`.
"""
from __future__ import annotations

import importlib.util
import time

import pytest

_NBA_API_INSTALLED = importlib.util.find_spec("nba_api") is not None


def test_module_imports_without_nba_api():
    """Lazy imports: importing the adapter needs no nba_api installed."""
    from app.sources import nba_api_adapter as adapter

    assert hasattr(adapter, "NbaApiAdapter")
    assert "T" in adapter.utcnow_iso()  # ISO-8601


def test_throttle_enforces_min_gap():
    from app.sources.nba_api_adapter import _Throttle

    t = _Throttle(0.05)
    start = time.monotonic()
    t.wait()  # first call: no wait
    t.wait()  # +1 gap
    t.wait()  # +1 gap
    assert time.monotonic() - start >= 0.09  # ~2 gaps of 0.05


def test_adapter_floors_delay_at_one_second():
    from app.sources.nba_api_adapter import NbaApiAdapter

    a = NbaApiAdapter(request_delay_s=0.1)
    assert a._throttle._min_gap >= 1.0


@pytest.mark.network
@pytest.mark.skipif(not _NBA_API_INSTALLED, reason="nba_api not installed")
def test_player_career_live():
    """Hits stats.nba.com — run with `pytest -m network` on a residential IP."""
    from app.sources.nba_api_adapter import NbaApiAdapter

    df = NbaApiAdapter().player_career(203999)  # Nikola Jokic
    assert len(df) >= 1
    assert "SEASON_ID" in df.columns
