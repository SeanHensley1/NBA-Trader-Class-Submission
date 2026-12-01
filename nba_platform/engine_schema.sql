CREATE TABLE IF NOT EXISTS api_capabilities (
 family TEXT PRIMARY KEY, endpoint TEXT NOT NULL, checked_at TEXT NOT NULL,
 status TEXT NOT NULL, rows_seen INTEGER, message TEXT
);
CREATE TABLE IF NOT EXISTS raw_stat_records (
 family TEXT NOT NULL, record_key TEXT NOT NULL, game_id INTEGER, player_id INTEGER,
 captured_at TEXT NOT NULL, payload_json TEXT NOT NULL,
 PRIMARY KEY(family,record_key)
);
CREATE INDEX IF NOT EXISTS raw_stats_game ON raw_stat_records(family,game_id,player_id);
CREATE TABLE IF NOT EXISTS supplemental_sync (
 family TEXT NOT NULL, game_date TEXT NOT NULL, checked_at TEXT NOT NULL,
 row_count INTEGER NOT NULL, status TEXT NOT NULL, PRIMARY KEY(family,game_date)
);
CREATE TABLE IF NOT EXISTS lineup_snapshots (
 snapshot_id TEXT PRIMARY KEY, captured_at TEXT NOT NULL, game_id INTEGER NOT NULL,
 team_id INTEGER NOT NULL, status TEXT NOT NULL, source_updated_at TEXT, payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS lineup_game ON lineup_snapshots(game_id,team_id,captured_at);
CREATE TABLE IF NOT EXISTS prop_model_registry (
 model_version TEXT NOT NULL, target TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('VALIDATED','EXPERIMENTAL','NOT_READY','DISABLED')),
 created_at TEXT NOT NULL, train_start TEXT, train_end TEXT, validation_start TEXT,
 validation_end TEXT, feature_schema_json TEXT NOT NULL, metrics_json TEXT NOT NULL,
 artifact_path TEXT NOT NULL, artifact_sha256 TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(model_version,target)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_prop_model ON prop_model_registry(target) WHERE active=1;
CREATE TABLE IF NOT EXISTS prop_predictions (
 prediction_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, game_id INTEGER, game_date TEXT,
 player_id INTEGER NOT NULL, player_name TEXT NOT NULL, team_id INTEGER, opponent_team_id INTEGER,
 team_name TEXT, opponent_name TEXT, is_home INTEGER,
 prop_type TEXT NOT NULL, user_line REAL NOT NULL, projection REAL,
 over_probability REAL, under_probability REAL, push_probability REAL,
 recommendation TEXT NOT NULL CHECK(recommendation IN ('OVER','UNDER','PASS','INVALID')),
 model_version TEXT, model_status TEXT NOT NULL, confidence_json TEXT NOT NULL,
 expected_minutes REAL, injury_status TEXT, lineup_status TEXT,
 prediction_stage TEXT NOT NULL DEFAULT 'PREGAME' CHECK(prediction_stage IN ('PREGAME','HALFTIME','LIVE')),
 context_json TEXT NOT NULL, supporting_json TEXT NOT NULL, risks_json TEXT NOT NULL,
 freshness_json TEXT NOT NULL, features_json TEXT, input_hash TEXT NOT NULL UNIQUE,
 valid INTEGER NOT NULL DEFAULT 1, invalidated_at TEXT, invalidation_reason TEXT
);
CREATE TABLE IF NOT EXISTS live_snapshots (
 snapshot_id TEXT PRIMARY KEY, captured_at TEXT NOT NULL, game_id INTEGER NOT NULL,
 period INTEGER, game_clock TEXT, home_score INTEGER, away_score INTEGER,
 score_differential INTEGER, payload_json TEXT NOT NULL
);
