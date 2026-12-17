"""Schema + derived-view tests for the SQLite cache (M1b foundation)."""
from __future__ import annotations

_NOW = "2026-11-30T00:00:00Z"


def test_schema_creates_core_tables(db):
    names = {r["name"] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    assert {
        "players", "teams", "games", "player_games",
        "seasons", "metric_catalog", "ingest_log",
    } <= names


def _seed_game(db, game_id):
    db.execute(
        "INSERT INTO games (game_id, game_date, season, status, source, fetched_at) "
        "VALUES (?, '2026-10-25', '2026-27', 'final', 'test', ?)",
        (game_id, _NOW),
    )


def _seed_line(db, game_id, pts, is_final=1):
    db.execute(
        "INSERT INTO player_games "
        "(player_id, game_id, season, pts, reb, ast, is_final, source, fetched_at) "
        "VALUES (203999, ?, '2026-27', ?, 10, 5, ?, 'test', ?)",
        (game_id, pts, is_final, _NOW),
    )


def test_player_seasons_view_aggregates_final_games(db):
    for gid, pts in (("0022600001", 20), ("0022600002", 30)):
        _seed_game(db, gid)
        _seed_line(db, gid, pts)
    db.commit()
    row = db.execute(
        "SELECT gp, pts_total FROM player_seasons WHERE player_id = 203999"
    ).fetchone()
    assert row["gp"] == 2
    assert row["pts_total"] == 50


def test_player_seasons_view_excludes_non_final(db):
    _seed_game(db, "0022600003")
    _seed_line(db, "0022600003", 25, is_final=0)  # provisional live row
    db.commit()
    row = db.execute(
        "SELECT gp FROM player_seasons WHERE player_id = 203999"
    ).fetchone()
    assert row is None  # non-final excluded, so no season row yet
