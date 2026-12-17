"""
nba_api source adapter — the ONLY module that imports nba_api.

Owns request throttling, retry/backoff, and `fetched_at` stamping.
Fetch methods return raw pandas DataFrames.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

import pandas as pd

from app.config import get_settings

_TIMEOUT = 30  # per-call read timeout (seconds)


def utcnow_iso() -> str:
    """UTC ISO-8601 timestamp for the `fetched_at` stamp."""
    return datetime.now(timezone.utc).isoformat()


class _Throttle:
    """Serialize calls and enforce a minimum gap — stats.nba.com throttles bursts."""

    def __init__(self, min_gap_s: float):
        self._min_gap = min_gap_s
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self) -> None:
        with self._lock:
            gap = time.monotonic() - self._last
            if gap < self._min_gap:
                time.sleep(self._min_gap - gap)
            self._last = time.monotonic()


class NbaApiAdapter:
    """Throttled, retrying fetch layer over nba_api."""

    def __init__(self, request_delay_s: float | None = None, max_retries: int | None = None):
        s = get_settings()
        # Floor the gap at 1s (nba_api etiquette) even if config is lower.
        delay = request_delay_s if request_delay_s is not None else s.nba_api_request_delay_seconds
        self._throttle = _Throttle(max(delay, 1.0))
        self._max_retries = max_retries if max_retries is not None else s.nba_api_max_retries

    # --- offline static (no network, no throttle) ---

    @staticmethod
    def find_player_id(full_name: str) -> int | None:
        from nba_api.stats.static import players

        hits = players.find_players_by_full_name(full_name)
        return hits[0]["id"] if hits else None

    @staticmethod
    def all_players() -> list[dict]:
        from nba_api.stats.static import players

        return players.get_players()

    @staticmethod
    def all_teams() -> list[dict]:
        from nba_api.stats.static import teams

        return teams.get_teams()

    # --- live fetch core: throttle + retry on transient network errors ---

    def _fetch(self, build):
        from requests.exceptions import ConnectionError as ReqConnErr
        from requests.exceptions import ReadTimeout
        from tenacity import (
            retry,
            retry_if_exception_type,
            stop_after_attempt,
            wait_exponential,
        )

        @retry(
            reraise=True,
            stop=stop_after_attempt(self._max_retries + 1),
            wait=wait_exponential(multiplier=1, min=1, max=20),
            retry=retry_if_exception_type((ReadTimeout, ReqConnErr)),
        )
        def _run():
            self._throttle.wait()
            return build()

        return _run()

    # --- fetch methods (verified endpoint/dataset names) ---

    def player_career(self, player_id: int) -> pd.DataFrame:
        """Season-by-season career totals (PlayerCareerStats)."""
        from nba_api.stats.endpoints import PlayerCareerStats

        return self._fetch(
            lambda: PlayerCareerStats(player_id=player_id, timeout=_TIMEOUT)
            .season_totals_regular_season.get_data_frame()
        )

    def player_info(self, player_id: int) -> pd.DataFrame:
        """Bio / profile fields (CommonPlayerInfo)."""
        from nba_api.stats.endpoints import CommonPlayerInfo

        return self._fetch(
            lambda: CommonPlayerInfo(player_id=player_id, timeout=_TIMEOUT)
            .common_player_info.get_data_frame()
        )

    def league_player_advanced(self, season: str) -> pd.DataFrame:
        """Per-player advanced line for a season (TS%/USG%/NET_RATING/AST%)."""
        from nba_api.stats.endpoints import LeagueDashPlayerStats

        return self._fetch(
            lambda: LeagueDashPlayerStats(
                season=season,
                per_mode_detailed="PerGame",
                measure_type_detailed_defense="Advanced",
                timeout=_TIMEOUT,
            ).league_dash_player_stats.get_data_frame()
        )

    def scoreboard(self, game_date: str) -> pd.DataFrame:
        """Games on a date (YYYY-MM-DD) with status — used to find Finals.
        Status/game_id parsing is finalized in the settle job against live columns."""
        from nba_api.stats.endpoints import ScoreboardV3

        return self._fetch(
            lambda: ScoreboardV3(game_date=game_date, timeout=_TIMEOUT).get_data_frames()[0]
        )

    def boxscore_traditional(self, game_id: str) -> pd.DataFrame:
        """Per-player traditional box for a finished game (game_id is a string)."""
        from nba_api.stats.endpoints import BoxScoreTraditionalV3

        return self._fetch(
            lambda: BoxScoreTraditionalV3(game_id=game_id, timeout=_TIMEOUT)
            .player_stats.get_data_frame()
        )

    def boxscore_advanced(self, game_id: str) -> pd.DataFrame:
        """Per-player advanced box for a finished game (TS%/USG%/NET_RATING…)."""
        from nba_api.stats.endpoints import BoxScoreAdvancedV3

        return self._fetch(
            lambda: BoxScoreAdvancedV3(game_id=game_id, timeout=_TIMEOUT)
            .player_stats.get_data_frame()
        )
