-- Compatibility schema for the original NBA data tables.
CREATE TABLE IF NOT EXISTS advanced_load_status (

            player_id INTEGER,
            seasons_key TEXT,

            player_name TEXT,

            status TEXT,

            rows_processed INTEGER DEFAULT 0,

            last_error TEXT,

            PRIMARY KEY (
                player_id,
                seasons_key
            )
        );

CREATE TABLE IF NOT EXISTS injury_snapshots (

        id INTEGER PRIMARY KEY AUTOINCREMENT,

        captured_at TEXT NOT NULL,

        player_id INTEGER NOT NULL,

        team_id INTEGER,

        first_name TEXT,

        last_name TEXT,

        status TEXT,

        return_date TEXT,

        description TEXT
    );

CREATE TABLE IF NOT EXISTS player_advanced_stats (

            player_id INTEGER,
            game_id INTEGER,

            season INTEGER,
            game_date TEXT,
            period INTEGER,

            pie REAL,

            pace REAL,
            pace_per_40 REAL,
            possessions REAL,

            assist_percentage REAL,
            assist_ratio REAL,
            assist_to_turnover REAL,

            turnover_ratio REAL,

            usage_percentage REAL,
            estimated_usage_percentage REAL,

            offensive_rating REAL,
            defensive_rating REAL,
            net_rating REAL,

            estimated_offensive_rating REAL,
            estimated_defensive_rating REAL,
            estimated_net_rating REAL,

            estimated_pace REAL,

            defensive_rebound_percentage REAL,
            offensive_rebound_percentage REAL,
            rebound_percentage REAL,

            effective_field_goal_percentage REAL,
            true_shooting_percentage REAL,

            pct_fga REAL,
            pct_fta REAL,
            pct_points REAL,
            pct_3pa REAL,
            pct_3pm REAL,
            pct_turnovers REAL,

            touches REAL,
            passes REAL,

            speed REAL,
            distance REAL,

            contested_shots REAL,
            deflections REAL,

            fouls_drawn REAL,

            points_paint REAL,
            points_fast_break REAL,

            PRIMARY KEY (
                player_id,
                game_id,
                period
            )
        );

CREATE TABLE IF NOT EXISTS player_game_stats (
            player_id INTEGER,
            game_id INTEGER,
            season INTEGER,
            game_date TEXT,
            minutes REAL,
            points INTEGER,
            rebounds INTEGER,
            assists INTEGER,
            threes INTEGER, team_id INTEGER, opponent_team_id INTEGER, is_home INTEGER, home_team_score INTEGER, visitor_team_score INTEGER, postseason INTEGER, fgm INTEGER, fga INTEGER, fg_pct REAL, fg3a INTEGER, fg3_pct REAL, ftm INTEGER, fta INTEGER, ft_pct REAL, oreb INTEGER, dreb INTEGER, steals INTEGER, blocks INTEGER, turnovers INTEGER, personal_fouls INTEGER, plus_minus INTEGER,

            PRIMARY KEY (player_id, game_id)
        );

CREATE TABLE IF NOT EXISTS player_load_status (
            player_id INTEGER,
            seasons_key TEXT,
            player_name TEXT,

            status TEXT,
            games_processed INTEGER DEFAULT 0,

            started_at TEXT,
            completed_at TEXT,
            last_error TEXT,

            PRIMARY KEY (
                player_id,
                seasons_key
            )
        );

CREATE TABLE IF NOT EXISTS players (
            player_id INTEGER PRIMARY KEY,
            first_name TEXT,
            last_name TEXT,
            team_id INTEGER,
            team_name TEXT
        );
