"""Settle-job tests — deterministic, no network, no pandas.

Fake frames use the UNVERIFIED source column names from settle.py's maps, so the
pipeline logic is validated regardless of whether those names match live nba_api;
the loud-fail validation (test_missing_column_raises) catches a real mismatch.
"""
from __future__ import annotations

import pytest

from app.ingest import settle


class _FakeFrame:
    """Minimal DataFrame stand-in: `.columns` + `.to_dict(orient="records")`."""

    def __init__(self, records):
        self._records = records

    @property
    def columns(self):
        return list(self._records[0].keys()) if self._records else []

    def to_dict(self, orient="records"):
        return list(self._records)


def _trad(person_id, pts):
    return {
        "personId": person_id, "teamId": 1610612743, "minutes": "34", "points": pts,
        "reboundsTotal": 12, "assists": 9, "steals": 1, "blocks": 1, "turnovers": 3,
        "foulsPersonal": 2, "fieldGoalsMade": 11, "fieldGoalsAttempted": 18,
        "threePointersMade": 1, "threePointersAttempted": 3, "freeThrowsMade": 7,
        "freeThrowsAttempted": 8, "reboundsOffensive": 2, "reboundsDefensive": 10,
        "plusMinusPoints": 8,
    }


def _adv(person_id):
    return {
        "personId": person_id, "trueShootingPercentage": 0.65,
        "usagePercentage": 0.31, "netRating": 10.2, "assistPercentage": 0.4,
    }


class _FakeAdapter:
    def __init__(self, pts=30):
        self._pts = pts

    def scoreboard(self, game_date):
        return _FakeFrame([
            {"gameId": "0022600001", "gameStatus": 3},   # Final -> ingested
            {"gameId": "0022600099", "gameStatus": 2},   # Live  -> excluded
        ])

    def boxscore_traditional(self, game_id):
        return _FakeFrame([_trad(203999, self._pts), _trad(201939, 20)])

    def boxscore_advanced(self, game_id):
        return _FakeFrame([_adv(203999), _adv(201939)])


def test_final_game_ids_filters_non_final():
    sb = _FakeAdapter().scoreboard("2026-10-25")
    assert settle.final_game_ids(sb) == ["0022600001"]


def test_settle_date_upserts_final_games(db):
    result = settle.settle_date(db, _FakeAdapter(), "2026-10-25", "2026-27")
    assert result == {"final_games": 1, "player_rows": 2}

    game = db.execute("SELECT status FROM games WHERE game_id='0022600001'").fetchone()
    assert game["status"] == "final"

    row = db.execute(
        "SELECT pts, ts_pct, is_final FROM player_games "
        "WHERE player_id=203999 AND game_id='0022600001'"
    ).fetchone()
    assert row["pts"] == 30
    assert row["ts_pct"] == 0.65
    assert row["is_final"] == 1


def test_settle_is_idempotent(db):
    settle.settle_date(db, _FakeAdapter(pts=30), "2026-10-25", "2026-27")
    settle.settle_date(db, _FakeAdapter(pts=42), "2026-10-25", "2026-27")  # re-run, updated score

    n = db.execute(
        "SELECT COUNT(*) AS c FROM player_games WHERE game_id='0022600001'"
    ).fetchone()["c"]
    assert n == 2  # upsert, not duplicate

    pts = db.execute(
        "SELECT pts FROM player_games WHERE player_id=203999 AND game_id='0022600001'"
    ).fetchone()["pts"]
    assert pts == 42  # second run overwrote in place


def test_missing_column_raises(db):
    class _BadAdapter(_FakeAdapter):
        def boxscore_traditional(self, game_id):
            return _FakeFrame([{"personId": 1, "points": 5}])  # missing most columns

    with pytest.raises(ValueError, match="missing expected columns"):
        settle.settle_game(db, _BadAdapter(), "0022600001", "2026-10-25", "2026-27")
