-- CourtIQ SQLite cache schema.
-- Raw source data separate from derived metrics. Every stat row carries source + fetched_at.
-- Breadth-core tables (shots/hustle/playtypes/matchups) arrive in M1c.

PRAGMA foreign_keys = ON;

-- Static reference data --------------------

CREATE TABLE IF NOT EXISTS players (
    player_id    INTEGER PRIMARY KEY,          -- NBA person_id
    full_name    TEXT NOT NULL,
    first_name   TEXT,
    last_name    TEXT,
    is_active    INTEGER,                      -- 0/1
    team_id      INTEGER,
    position     TEXT,
    height       TEXT,
    weight       TEXT,
    country      TEXT,
    draft_year   TEXT,
    slug         TEXT,
    source       TEXT NOT NULL,
    fetched_at   TEXT NOT NULL                 -- ISO-8601 UTC
);

CREATE TABLE IF NOT EXISTS teams (
    team_id      INTEGER PRIMARY KEY,
    abbreviation TEXT NOT NULL,
    full_name    TEXT NOT NULL,
    conference   TEXT,
    division     TEXT,
    source       TEXT NOT NULL,
    fetched_at   TEXT NOT NULL
);

-- Games: the ingestion watermark -------------------

CREATE TABLE IF NOT EXISTS games (
    game_id       TEXT PRIMARY KEY,                     -- 10-char string, e.g. "0022600123"
    game_date     TEXT NOT NULL,                        -- YYYY-MM-DD
    season        TEXT NOT NULL,                        -- "YYYY-YY"
    home_team_id  INTEGER,
    away_team_id  INTEGER,
    status        TEXT NOT NULL DEFAULT 'scheduled',    -- schedule | live | final
    source        TEXT NOT NULL,
    fetched_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_games_date   ON games (game_date);
CREATE INDEX IF NOT EXISTS idx_games_season ON games (season);
CREATE INDEX IF NOT EXISTS idx_games_status ON games (status);

-- Per-game grain: one row per player per game ----------------------------------------

CREATE TABLE IF NOT EXISTS player_games (
    player_id   INTEGER NOT NULL,
    game_id     TEXT NOT NULL,
    season      TEXT NOT NULL,
    team_id     INTEGER,
    min         REAL,
    pts         INTEGER,
    reb         INTEGER,
    ast         INTEGER,
    stl         INTEGER,
    blk         INTEGER,
    tov         INTEGER,
    pf          INTEGER,
    fgm         INTEGER,
    fga         INTEGER,
    fg3m        INTEGER,
    fg3a        INTEGER,
    ftm         INTEGER,
    fta         INTEGER,
    oreb        INTEGER,
    dreb        INTEGER,
    plus_minus  REAL,
    -- that game's advanced line (from BoxScoreAdvancedV3)
    ts_pct      REAL,
    usg_pct     REAL,
    net_rating  REAL,
    ast_pct     REAL,
    is_final    INTEGER NOT NULL DEFAULT 0,    -- live rows provisional until settled
    source      TEXT NOT NULL,
    fetched_at  TEXT NOT NULL,
    PRIMARY KEY (player_id, game_id),
    FOREIGN KEY (game_id) REFERENCES games (game_id)
);
CREATE INDEX IF NOT EXISTS idx_pg_player ON player_games (player_id, season);
CREATE INDEX IF NOT EXISTS idx_pg_season ON player_games (season);
CREATE INDEX IF NOT EXISTS idx_pg_team ON player_games (team_id);

-- Bookkeeping. ------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS metric_catalog (
    metric_key   TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    formula      TEXT,
    source       TEXT,
    unit         TEXT
);

CREATE TABLE IF NOT EXISTS ingest_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    source     TEXT NOT NULL,
    endpoint   TEXT NOT NULL,
    scope      TEXT,                            -- game_id or season
    row_count  INTEGER,
    status     TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);

-- Per-season data-coverage: which families exist per era + completeness.
-- Drives era-aware ingestion and graceful degradation (no fabricated zeros).
CREATE TABLE IF NOT EXISTS seasons (
    season       TEXT PRIMARY KEY,             -- "YYYY-YY"
    first_game   TEXT,
    last_game    TEXT,
    has_box      INTEGER NOT NULL DEFAULT 0,
    has_advanced INTEGER NOT NULL DEFAULT 0,
    has_shots    INTEGER NOT NULL DEFAULT 0,
    has_hustle   INTEGER NOT NULL DEFAULT 0,
    has_playtype INTEGER NOT NULL DEFAULT 0,
    has_matchup  INTEGER NOT NULL DEFAULT 0,
    has_pbp      INTEGER NOT NULL DEFAULT 0,    -- P1/P2
    has_tracking INTEGER NOT NULL DEFAULT 0,    -- P1/P2
    completeness TEXT,                           -- e.g. 'partial: box only (pre-1996)'
    source       TEXT,
    fetched_at   TEXT
);

-- Derived season view: counting-stat aggregation from game rows.
-- NOTE: advanced RATES (ts_pct/usg_pct/net_rating) are NOT averaged here — the DAL
-- recomputes them from accumulated totals/possessions. This view exposes sums + GP only.
CREATE VIEW IF NOT EXISTS player_seasons AS
SELECT
    player_id,
    season,
    COUNT(*)      AS gp,
    SUM(pts)      AS pts_total,
    SUM(reb)      AS reb_total,
    SUM(ast)      AS ast_total,
    SUM(stl)      AS stl_total,
    SUM(blk)      AS blk_total,
    SUM(tov)      AS tov_total,
    SUM(fgm)      AS fgm_total,
    SUM(fga)      AS fga_total,
    SUM(fg3m)     AS fg3m_total,
    SUM(fg3a)     AS fg3a_total,
    SUM(ftm)      AS ftm_total,
    SUM(fta)      AS fta_total,
    SUM(min)      AS min_total,
    MAX(fetched_at) AS last_fetched_at
FROM player_games
WHERE is_final = 1
GROUP BY player_id, season;
