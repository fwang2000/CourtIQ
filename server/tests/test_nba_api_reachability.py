"""nba_api reachability smoke tests.

Self-contained — these call nba_api directly, NOT the one-off M1a spike script, so
the test suite no longer depends on scripts/nba_api_spike.py. The M1a spike already
proved reachability (verdict GO, 2026-11-30); this keeps a lightweight standing
check so a future nba_api breakage (unofficial endpoints change) surfaces in CI.

- offline: static player lookup, no network (whole module skipped if nba_api absent)
- network: one live stats.nba.com call (deselected by default; run with -m network)
"""
from __future__ import annotations

import importlib.util

import pytest

_NBA_API_INSTALLED = importlib.util.find_spec("nba_api") is not None

pytestmark = pytest.mark.skipif(not _NBA_API_INSTALLED, reason="nba_api not installed")

_JOKIC_ID = 203999  # stable NBA person_id, used as a known-good fixture


def test_static_player_lookup_offline():
    """Offline (no network): the static bundle resolves a known player + 30 teams."""
    from nba_api.stats.static import players, teams

    matches = players.find_players_by_full_name("Nikola Jokic")
    assert matches
    assert matches[0]["id"] == _JOKIC_ID
    assert len(teams.get_teams()) == 30


@pytest.mark.network
def test_live_player_career_reachable():
    """Hits stats.nba.com — run with `pytest -m network` on a residential IP."""
    from nba_api.stats.endpoints import PlayerCareerStats

    df = (
        PlayerCareerStats(player_id=_JOKIC_ID, timeout=30)
        .season_totals_regular_season.get_data_frame()
    )
    assert len(df) >= 1
    assert "SEASON_ID" in df.columns
