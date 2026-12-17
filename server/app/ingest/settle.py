"""
Settle job: scoreboard -> Final games -> box scores -> upsert player_games.

Idempotent on game_id; writes authoritative is_final=1 rows.

The V3 column maps below are UNVERIFIED nba_api names (pref: never trust nba_api
column names from memory). Run inspect_columns() once against a live Final game to
confirm/lock them; the mappers validate presence and raise on mismatch rather than
inserting NULLs. `minutes` is a V3 duration string — parsing to a number is a TODO
to finalize on live data.

Frames are duck-typed (`.columns`, `.to_dict(orient="records")`) so this module and
its tests need no pandas import.
"""
from __future__ import annotations

import sqlite3

from app.sources.nba_api_adapter import utcnow_iso

SOURCE = "nba_api"
FINAL_STATUS = 3  # V3 gameStatus: 1 scheduled, 2 live, 3 final (UNVERIFIED)

# schema_col -> UNVERIFIED V3 source_col. Confirm via inspect_columns().
SCOREBOARD_MAP = {"game_id": "gameId", "status": "gameStatus"}
BOX_TRAD_MAP = {
    "player_id": "personId",
    "team_id": "teamId",
    "min": "minutes",
    "pts": "points",
    "reb": "reboundsTotal",
    "ast": "assists",
    "stl": "steals",
    "blk": "blocks",
    "tov": "turnovers",
    "pf": "foulsPersonal",
    "fgm": "fieldGoalsMade",
    "fga": "fieldGoalsAttempted",
    "fg3m": "threePointersMade",
    "fg3a": "threePointersAttempted",
    "ftm": "freeThrowsMade",
    "fta": "freeThrowsAttempted",
    "oreb": "reboundsOffensive",
    "dreb": "reboundsDefensive",
    "plus_minus": "plusMinusPoints",
}
BOX_ADV_MAP = {
    "player_id": "personId",
    "ts_pct": "trueShootingPercentage",
    "usg_pct": "usagePercentage",
    "net_rating": "netRating",
    "ast_pct": "assistPercentage",
}

_PG_COLS = [
    "player_id", "game_id", "season", "team_id", "min", "pts", "reb", "ast", "stl",
    "blk", "tov", "pf", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb",
    "plus_minus", "ts_pct", "usg_pct", "net_rating", "ast_pct", "is_final", "source",
    "fetched_at",
]


def _require(df, source_cols, ctx: str) -> None:
    cols = list(df.columns)
    missing = [c for c in source_cols if c not in cols]
    if missing:
        raise ValueError(f"{ctx}: missing expected columns {missing}; got {cols}")


def _map_by_player(df, mapping: dict, ctx: str) -> dict:
    _require(df, list(mapping.values()), ctx)
    out = {}
    for rec in df.to_dict(orient="records"):
        row = {schema: rec.get(src) for schema, src in mapping.items()}
        out[row["player_id"]] = row
    return out


def final_game_ids(scoreboard_df) -> list[str]:
    """Game ids whose status is Final."""
    _require(scoreboard_df, list(SCOREBOARD_MAP.values()), "scoreboard")
    gid, status = SCOREBOARD_MAP["game_id"], SCOREBOARD_MAP["status"]
    return [
        str(r[gid]) for r in scoreboard_df.to_dict(orient="records")
        if r.get(status) == FINAL_STATUS
    ]


def settle_game(conn: sqlite3.Connection, adapter, game_id: str, game_date: str, season: str) -> int:
    """Ingest one finished game's per-player lines. Returns rows upserted."""
    trad = _map_by_player(adapter.boxscore_traditional(game_id), BOX_TRAD_MAP, "boxscore_traditional")
    adv = _map_by_player(adapter.boxscore_advanced(game_id), BOX_ADV_MAP, "boxscore_advanced")
    now = utcnow_iso()
    _upsert_game(conn, game_id, game_date, season, now)
    count = 0
    for pid, row in trad.items():
        row.update({k: v for k, v in adv.get(pid, {}).items() if k != "player_id"})
        row.update({"game_id": game_id, "season": season, "is_final": 1,
                    "source": SOURCE, "fetched_at": now})
        _upsert_player_game(conn, row)
        count += 1
    conn.commit()
    return count


def settle_date(conn: sqlite3.Connection, adapter, game_date: str, season: str) -> dict:
    """Ingest every Final game on game_date (YYYY-MM-DD). Idempotent."""
    finals = final_game_ids(adapter.scoreboard(game_date))
    rows = sum(settle_game(conn, adapter, gid, game_date, season) for gid in finals)
    _log(conn, "scoreboard+boxscore", game_date, len(finals), "ok")
    conn.commit()
    return {"final_games": len(finals), "player_rows": rows}


def inspect_columns(adapter, game_id: str) -> dict:
    """One-time: dump live column names so the UNVERIFIED maps can be locked."""
    return {
        "boxscore_traditional": list(adapter.boxscore_traditional(game_id).columns),
        "boxscore_advanced": list(adapter.boxscore_advanced(game_id).columns),
    }


def _upsert_player_game(conn: sqlite3.Connection, row: dict) -> None:
    cols = [c for c in _PG_COLS if c in row]
    placeholders = ",".join("?" for _ in cols)
    updates = ",".join(f"{c}=excluded.{c}" for c in cols if c not in ("player_id", "game_id"))
    conn.execute(
        f"INSERT INTO player_games ({','.join(cols)}) VALUES ({placeholders}) "
        f"ON CONFLICT(player_id, game_id) DO UPDATE SET {updates}",
        [row[c] for c in cols],
    )


def _upsert_game(conn: sqlite3.Connection, game_id: str, game_date: str, season: str, now: str) -> None:
    conn.execute(
        "INSERT INTO games (game_id, game_date, season, status, source, fetched_at) "
        "VALUES (?,?,?,?,?,?) "
        "ON CONFLICT(game_id) DO UPDATE SET status=excluded.status, fetched_at=excluded.fetched_at",
        (game_id, game_date, season, "final", SOURCE, now),
    )


def _log(conn: sqlite3.Connection, endpoint: str, scope: str, row_count: int, status: str) -> None:
    conn.execute(
        "INSERT INTO ingest_log (source, endpoint, scope, row_count, status, fetched_at) "
        "VALUES (?,?,?,?,?,?)",
        (SOURCE, endpoint, scope, row_count, status, utcnow_iso()),
    )
