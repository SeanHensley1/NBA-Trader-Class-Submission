CREATE TABLE IF NOT EXISTS data_freshness (
 source TEXT PRIMARY KEY, last_attempt TEXT, last_success TEXT,
 status TEXT NOT NULL, error TEXT, details_json TEXT
);
CREATE TABLE IF NOT EXISTS pipeline_runs (
 run_id TEXT PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT,
 status TEXT NOT NULL, summary_json TEXT
);
CREATE TABLE IF NOT EXISTS events (
 event_id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, run_id TEXT,
 level TEXT NOT NULL, category TEXT NOT NULL, message TEXT NOT NULL,
 game_id INTEGER, player_id INTEGER
);
CREATE TABLE IF NOT EXISTS schedule_games (
 game_id INTEGER PRIMARY KEY, game_date TEXT NOT NULL, tipoff_at TEXT,
 status TEXT, status_state TEXT, season INTEGER, postseason INTEGER,
 home_team_id INTEGER, home_team_name TEXT, away_team_id INTEGER,
 away_team_name TEXT, fetched_at TEXT NOT NULL, raw_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS game_sync (
 game_id INTEGER PRIMARY KEY, game_date TEXT NOT NULL,
 basic_complete_at TEXT, advanced_complete_at TEXT, last_error TEXT
);
CREATE TABLE IF NOT EXISTS roster_snapshots (
 captured_at TEXT NOT NULL, player_id INTEGER NOT NULL,
 player_name TEXT, team_id INTEGER NOT NULL, team_name TEXT,
 PRIMARY KEY(captured_at, player_id)
);
CREATE TABLE IF NOT EXISTS injury_batches (
 captured_at TEXT PRIMARY KEY, row_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS model_registry (
 model_version TEXT PRIMARY KEY, model_name TEXT NOT NULL,
 model_path TEXT NOT NULL, artifact_sha256 TEXT NOT NULL,
 registered_at TEXT NOT NULL, artifact_modified_at TEXT,
 feature_version TEXT NOT NULL, feature_schema_json TEXT NOT NULL,
 validation_mae REAL, validation_notes TEXT, active INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_model ON model_registry(active) WHERE active=1;
CREATE TABLE IF NOT EXISTS predictions (
 prediction_id TEXT PRIMARY KEY, run_id TEXT, generated_at TEXT NOT NULL,
 game_id INTEGER NOT NULL, game_date TEXT NOT NULL, player_id INTEGER NOT NULL,
 player_name TEXT, team_id INTEGER, team_name TEXT,
 opponent_team_id INTEGER, opponent_team_name TEXT, is_home INTEGER,
 prediction_stage TEXT NOT NULL CHECK(prediction_stage IN ('PREGAME','HALFTIME','LIVE')),
 model_name TEXT, model_version TEXT NOT NULL REFERENCES model_registry(model_version),
 projected_points REAL, probability REAL, probabilities_json TEXT,
 prop_type TEXT, prop_line REAL, injury_status TEXT, injury_captured_at TEXT,
 data_as_of TEXT NOT NULL, freshness_json TEXT NOT NULL,
 feature_version TEXT, features_json TEXT, input_hash TEXT NOT NULL,
 status TEXT NOT NULL, skip_reason TEXT,
 period INTEGER, game_clock TEXT, current_team_score INTEGER,
 current_opponent_score INTEGER, player_current_points REAL,
 player_current_minutes REAL, current_fga REAL, current_3pa REAL,
 current_fta REAL, current_fouls REAL, current_pace REAL, snapshot_at TEXT,
 UNIQUE(game_id, player_id, prediction_stage, model_version, input_hash)
);
CREATE INDEX IF NOT EXISTS predictions_game ON predictions(game_date, game_id, player_id);
CREATE TABLE IF NOT EXISTS market_snapshots (
 snapshot_id TEXT PRIMARY KEY, captured_at TEXT NOT NULL, provider TEXT,
 market_id TEXT, contract_id TEXT, bid REAL, ask REAL, last_price REAL,
 volume REAL, liquidity REAL, implied_probability REAL, game_id INTEGER,
 player_id INTEGER, prop_type TEXT, prop_line REAL
);
CREATE TABLE IF NOT EXISTS opportunities (
 opportunity_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
 prediction_id TEXT REFERENCES predictions(prediction_id),
 snapshot_id TEXT REFERENCES market_snapshots(snapshot_id),
 model_probability REAL, market_probability REAL, edge REAL,
 side TEXT, strategy_version TEXT, strategy_decision TEXT,
 risk_decision TEXT, rejection_reason TEXT, context_json TEXT
);
CREATE TABLE IF NOT EXISTS decisions (
 decision_id TEXT PRIMARY KEY, opportunity_id TEXT REFERENCES opportunities(opportunity_id),
 created_at TEXT NOT NULL, layer TEXT NOT NULL, accepted INTEGER NOT NULL,
 reason TEXT NOT NULL, config_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trades (
 trade_id TEXT PRIMARY KEY, prediction_id TEXT REFERENCES predictions(prediction_id),
 opportunity_id TEXT REFERENCES opportunities(opportunity_id), created_at TEXT,
 game_id INTEGER, player_id INTEGER, player_name TEXT, team_id INTEGER,
 opponent_team_id INTEGER, is_home INTEGER, injury_status TEXT,
 prediction_stage TEXT CHECK(prediction_stage IN ('PREGAME','HALFTIME','LIVE')),
 provider TEXT, market_id TEXT, contract_id TEXT, prop_type TEXT, prop_line REAL,
 side TEXT, model_projection REAL, model_probability REAL, market_probability REAL,
 edge REAL, requested_size REAL, filled_size REAL, entry_price REAL, exit_price REAL,
 current_price REAL, amount_risked REAL, status TEXT,
 mode TEXT NOT NULL CHECK(mode IN ('PAPER','LIVE')),
 result TEXT, realized_pnl REAL, unrealized_pnl REAL, settled_at TEXT,
 strategy_version TEXT, model_version TEXT, rejection_reason TEXT, notes TEXT
);
CREATE TRIGGER IF NOT EXISTS block_live_trade_insert BEFORE INSERT ON trades
 WHEN NEW.mode='LIVE' BEGIN SELECT RAISE(ABORT, 'Live trading disabled'); END;
CREATE TRIGGER IF NOT EXISTS block_live_trade_update BEFORE UPDATE ON trades
 WHEN NEW.mode='LIVE' BEGIN SELECT RAISE(ABORT, 'Live trading disabled'); END;
