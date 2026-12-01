import sqlite3
from datetime import datetime, timezone


DB_NAME = "nba_trader.db"


# -----------------------------------
# CONNECTION
# -----------------------------------

def connect():
    return sqlite3.connect(DB_NAME)


# -----------------------------------
# ADD MISSING GAME COLUMNS
# -----------------------------------

def add_missing_columns(cursor):

    cursor.execute(
        "PRAGMA table_info(player_game_stats)"
    )

    existing_columns = {
        row[1]
        for row in cursor.fetchall()
    }

    columns = {
        "team_id": "INTEGER",
        "opponent_team_id": "INTEGER",
        "is_home": "INTEGER",

        "home_team_score": "INTEGER",
        "visitor_team_score": "INTEGER",
        "postseason": "INTEGER",

        "fgm": "INTEGER",
        "fga": "INTEGER",
        "fg_pct": "REAL",

        "fg3a": "INTEGER",
        "fg3_pct": "REAL",

        "ftm": "INTEGER",
        "fta": "INTEGER",
        "ft_pct": "REAL",

        "oreb": "INTEGER",
        "dreb": "INTEGER",

        "steals": "INTEGER",
        "blocks": "INTEGER",
        "turnovers": "INTEGER",
        "personal_fouls": "INTEGER",
        "plus_minus": "REAL"
    }

    for name, data_type in columns.items():

        if name not in existing_columns:

            cursor.execute(
                f"""
                ALTER TABLE player_game_stats
                ADD COLUMN {name} {data_type}
                """
            )


# -----------------------------------
# INITIALIZE DATABASE
# -----------------------------------

def initialize_database():

    connection = connect()
    cursor = connection.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS players (
            player_id INTEGER PRIMARY KEY,
            first_name TEXT,
            last_name TEXT,
            team_id INTEGER,
            team_name TEXT
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS player_game_stats (
            player_id INTEGER,
            game_id INTEGER,
            season INTEGER,
            game_date TEXT,
            minutes REAL,

            points INTEGER,
            rebounds INTEGER,
            assists INTEGER,
            threes INTEGER,

            PRIMARY KEY (
                player_id,
                game_id
            )
        )
        """
    )

    add_missing_columns(cursor)

    # Tracks which players have already
    # completed a historical download.
    cursor.execute(
        """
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
        )
        """
    )

    connection.commit()
    connection.close()


# -----------------------------------
# SAVE PLAYER
# -----------------------------------

def save_player(player):

    connection = connect()
    cursor = connection.cursor()

    cursor.execute(
        """
        INSERT INTO players (
            player_id,
            first_name,
            last_name,
            team_id,
            team_name
        )

        VALUES (?, ?, ?, ?, ?)

        ON CONFLICT(player_id)
        DO UPDATE SET

            first_name = excluded.first_name,
            last_name = excluded.last_name,
            team_id = excluded.team_id,
            team_name = excluded.team_name
        """,
        (
            player["id"],
            player["first_name"],
            player["last_name"],
            player["team"]["id"],
            player["team"]["full_name"]
        )
    )

    connection.commit()
    connection.close()


# -----------------------------------
# MINUTES
# -----------------------------------

def convert_minutes(value):

    if value is None:
        return 0

    value = str(value)

    if ":" in value:

        pieces = value.split(":")

        try:

            minutes = int(pieces[0])
            seconds = int(pieces[1])

            return (
                minutes
                + seconds / 60
            )

        except ValueError:

            return 0

    try:

        return float(value)

    except ValueError:

        return 0


# -----------------------------------
# SAVE MANY GAMES AT ONCE
# -----------------------------------

def save_games(stats, player_id):

    connection = connect()
    cursor = connection.cursor()

    processed = 0

    for stat in stats:

        game = stat["game"]
        team = stat["team"]

        team_id = team["id"]

        home_team_id = game["home_team_id"]
        visitor_team_id = game["visitor_team_id"]


        if team_id == home_team_id:

            is_home = 1

            opponent_team_id = (
                visitor_team_id
            )

        else:

            is_home = 0

            opponent_team_id = (
                home_team_id
            )


        cursor.execute(
            """
            INSERT INTO player_game_stats (

                player_id,
                game_id,
                season,
                game_date,
                minutes,

                points,
                rebounds,
                assists,
                threes,

                team_id,
                opponent_team_id,
                is_home,

                home_team_score,
                visitor_team_score,
                postseason,

                fgm,
                fga,
                fg_pct,

                fg3a,
                fg3_pct,

                ftm,
                fta,
                ft_pct,

                oreb,
                dreb,

                steals,
                blocks,
                turnovers,
                personal_fouls,
                plus_minus
            )

            VALUES (
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?,
                ?, ?,
                ?, ?, ?,
                ?, ?,
                ?, ?, ?, ?, ?
            )

            ON CONFLICT(player_id, game_id)
            DO UPDATE SET

                season = excluded.season,
                game_date = excluded.game_date,
                minutes = excluded.minutes,

                points = excluded.points,
                rebounds = excluded.rebounds,
                assists = excluded.assists,
                threes = excluded.threes,

                team_id = excluded.team_id,
                opponent_team_id = excluded.opponent_team_id,
                is_home = excluded.is_home,

                home_team_score = excluded.home_team_score,
                visitor_team_score = excluded.visitor_team_score,
                postseason = excluded.postseason,

                fgm = excluded.fgm,
                fga = excluded.fga,
                fg_pct = excluded.fg_pct,

                fg3a = excluded.fg3a,
                fg3_pct = excluded.fg3_pct,

                ftm = excluded.ftm,
                fta = excluded.fta,
                ft_pct = excluded.ft_pct,

                oreb = excluded.oreb,
                dreb = excluded.dreb,

                steals = excluded.steals,
                blocks = excluded.blocks,
                turnovers = excluded.turnovers,
                personal_fouls = excluded.personal_fouls,
                plus_minus = excluded.plus_minus
            """,
            (
                player_id,
                game["id"],
                game["season"],
                game["date"],
                convert_minutes(
                    stat.get("min")
                ),

                stat.get("pts", 0),
                stat.get("reb", 0),
                stat.get("ast", 0),
                stat.get("fg3m", 0),

                team_id,
                opponent_team_id,
                is_home,

                game.get(
                    "home_team_score"
                ),

                game.get(
                    "visitor_team_score"
                ),

                int(
                    game.get(
                        "postseason",
                        False
                    )
                ),

                stat.get("fgm", 0),
                stat.get("fga", 0),
                stat.get("fg_pct", 0),

                stat.get("fg3a", 0),
                stat.get("fg3_pct", 0),

                stat.get("ftm", 0),
                stat.get("fta", 0),
                stat.get("ft_pct", 0),

                stat.get("oreb", 0),
                stat.get("dreb", 0),

                stat.get("stl", 0),
                stat.get("blk", 0),
                stat.get("turnover", 0),
                stat.get("pf", 0),
                stat.get("plus_minus", 0)
            )
        )

        processed += 1


    connection.commit()
    connection.close()

    return processed


# -----------------------------------
# KEEP OLD main.py COMPATIBLE
# -----------------------------------

def save_game(stat, player_id):

    save_games(
        [stat],
        player_id
    )


# -----------------------------------
# LOAD STATUS
# -----------------------------------

def utc_now():

    return (
        datetime
        .now(timezone.utc)
        .isoformat()
    )


def is_player_complete(
    player_id,
    seasons_key
):

    connection = connect()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT status
        FROM player_load_status

        WHERE player_id = ?
        AND seasons_key = ?
        """,
        (
            player_id,
            seasons_key
        )
    )

    row = cursor.fetchone()

    connection.close()

    return (
        row is not None
        and row[0] == "complete"
    )


def mark_player_started(
    player_id,
    player_name,
    seasons_key
):

    connection = connect()
    cursor = connection.cursor()

    cursor.execute(
        """
        INSERT INTO player_load_status (
            player_id,
            seasons_key,
            player_name,
            status,
            games_processed,
            started_at,
            completed_at,
            last_error
        )

        VALUES (?, ?, ?, ?, ?, ?, ?, ?)

        ON CONFLICT(
            player_id,
            seasons_key
        )

        DO UPDATE SET

            player_name = excluded.player_name,
            status = excluded.status,
            started_at = excluded.started_at,
            last_error = NULL
        """,
        (
            player_id,
            seasons_key,
            player_name,
            "loading",
            0,
            utc_now(),
            None,
            None
        )
    )

    connection.commit()
    connection.close()


def mark_player_complete(
    player_id,
    player_name,
    seasons_key,
    games_processed
):

    connection = connect()
    cursor = connection.cursor()

    cursor.execute(
        """
        INSERT INTO player_load_status (
            player_id,
            seasons_key,
            player_name,
            status,
            games_processed,
            started_at,
            completed_at,
            last_error
        )

        VALUES (?, ?, ?, ?, ?, ?, ?, ?)

        ON CONFLICT(
            player_id,
            seasons_key
        )

        DO UPDATE SET

            player_name = excluded.player_name,
            status = excluded.status,
            games_processed = excluded.games_processed,
            completed_at = excluded.completed_at,
            last_error = NULL
        """,
        (
            player_id,
            seasons_key,
            player_name,
            "complete",
            games_processed,
            utc_now(),
            utc_now(),
            None
        )
    )

    connection.commit()
    connection.close()


def mark_player_error(
    player_id,
    player_name,
    seasons_key,
    error_message
):

    connection = connect()
    cursor = connection.cursor()

    cursor.execute(
        """
        INSERT INTO player_load_status (
            player_id,
            seasons_key,
            player_name,
            status,
            games_processed,
            started_at,
            completed_at,
            last_error
        )

        VALUES (?, ?, ?, ?, ?, ?, ?, ?)

        ON CONFLICT(
            player_id,
            seasons_key
        )

        DO UPDATE SET

            player_name = excluded.player_name,
            status = excluded.status,
            last_error = excluded.last_error
        """,
        (
            player_id,
            seasons_key,
            player_name,
            "error",
            0,
            utc_now(),
            None,
            str(error_message)
        )
    )

    connection.commit()
    connection.close()


# -----------------------------------
# SUMMARY
# -----------------------------------

def print_database_summary():

    connection = connect()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT COUNT(*)
        FROM players
        """
    )

    player_count = cursor.fetchone()[0]


    cursor.execute(
        """
        SELECT COUNT(*)
        FROM player_game_stats
        """
    )

    game_count = cursor.fetchone()[0]


    cursor.execute(
        """
        SELECT COUNT(*)
        FROM player_load_status
        WHERE status = 'complete'
        """
    )

    completed_count = (
        cursor.fetchone()[0]
    )


    connection.close()


    print()
    print("DATABASE SUMMARY")
    print("=" * 55)

    print(
        "Players saved:",
        player_count
    )

    print(
        "Player-game rows:",
        game_count
    )

    print(
        "Historical loads completed:",
        completed_count
    )