import os
import time
import sqlite3
import requests

from dotenv import load_dotenv


# -----------------------------------
# SETTINGS
# -----------------------------------

DB_NAME = "nba_trader.db"

SEASONS = [
    2023,
    2024,
    2025
]

SEASONS_KEY = ",".join(
    str(season)
    for season in SEASONS
)

# Start with 10 players.
# The script remembers who is complete.
BATCH_SIZE = 999

# Safe even if your GOAT trial
# is still using the 5 req/min limit.
REQUEST_DELAY_SECONDS = 0.2

ADVANCED_URL = (
    "https://api.balldontlie.io/"
    "nba/v2/stats/advanced"
)


# -----------------------------------
# API KEY
# -----------------------------------

load_dotenv()

api_key = os.getenv(
    "BALLDONTLIE_API_KEY"
)


if not api_key:

    raise ValueError(
        "BALLDONTLIE_API_KEY missing from .env"
    )


HEADERS = {
    "Authorization": api_key
}


# -----------------------------------
# DATABASE
# -----------------------------------

def connect():

    return sqlite3.connect(
        DB_NAME
    )


def initialize_advanced_tables():

    connection = connect()

    cursor = connection.cursor()


    cursor.execute(
        """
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
        )
        """
    )


    cursor.execute(
        """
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
        )
        """
    )


    connection.commit()

    connection.close()


# -----------------------------------
# API REQUEST
# -----------------------------------

def api_get(
    url,
    params
):

    attempts = 0


    while attempts < 5:

        attempts += 1


        try:

            response = requests.get(
                url,
                headers=HEADERS,
                params=params,
                timeout=30
            )


            if response.status_code == 429:

                print(
                    "⚠️ Rate limit hit."
                )

                print(
                    "Waiting before retry..."
                )

                time.sleep(
                    REQUEST_DELAY_SECONDS * 2
                )

                continue


            response.raise_for_status()

            result = response.json()


            time.sleep(
                REQUEST_DELAY_SECONDS
            )


            return result


        except requests.RequestException as error:

            print(
                "⚠️ API request failed:"
            )

            print(
                error
            )


            if attempts >= 5:

                raise


            time.sleep(
                REQUEST_DELAY_SECONDS
            )


    raise RuntimeError(
        "API failed after retries."
    )


# -----------------------------------
# PLAYER LIST
# -----------------------------------

def get_database_players():

    connection = connect()

    cursor = connection.cursor()


    cursor.execute(
        """
        SELECT
            player_id,
            first_name,
            last_name

        FROM players

        ORDER BY player_id
        """
    )


    rows = cursor.fetchall()

    connection.close()


    players = []


    for row in rows:

        players.append(
            {
                "player_id":
                    row[0],

                "player_name":
                    (
                        row[1]
                        + " "
                        + row[2]
                    )
            }
        )


    return players


# -----------------------------------
# STATUS
# -----------------------------------

def is_complete(
    player_id
):

    connection = connect()

    cursor = connection.cursor()


    cursor.execute(
        """
        SELECT status

        FROM advanced_load_status

        WHERE player_id = ?
        AND seasons_key = ?
        """,
        (
            player_id,
            SEASONS_KEY
        )
    )


    row = cursor.fetchone()

    connection.close()


    return (
        row is not None
        and row[0] == "complete"
    )


def mark_status(
    player_id,
    player_name,
    status,
    rows_processed=0,
    error=None
):

    connection = connect()

    cursor = connection.cursor()


    cursor.execute(
        """
        INSERT INTO advanced_load_status (

            player_id,
            seasons_key,
            player_name,
            status,
            rows_processed,
            last_error
        )

        VALUES (?, ?, ?, ?, ?, ?)

        ON CONFLICT(
            player_id,
            seasons_key
        )

        DO UPDATE SET

            player_name =
                excluded.player_name,

            status =
                excluded.status,

            rows_processed =
                excluded.rows_processed,

            last_error =
                excluded.last_error
        """,
        (
            player_id,
            SEASONS_KEY,
            player_name,
            status,
            rows_processed,
            error
        )
    )


    connection.commit()

    connection.close()


# -----------------------------------
# DOWNLOAD ADVANCED STATS
# -----------------------------------

def get_player_advanced_stats(
    player_id
):

    all_rows = []

    cursor = None


    while True:

        params = [
            (
                "player_ids[]",
                player_id
            ),

            (
                "period",
                0
            ),

            (
                "per_page",
                100
            )
        ]


        for season in SEASONS:

            params.append(
                (
                    "seasons[]",
                    season
                )
            )


        if cursor is not None:

            params.append(
                (
                    "cursor",
                    cursor
                )
            )


        result = api_get(
            ADVANCED_URL,
            params
        )


        all_rows.extend(
            result.get(
                "data",
                []
            )
        )


        cursor = (
            result
            .get("meta", {})
            .get("next_cursor")
        )


        if cursor is None:

            break


    return all_rows


# -----------------------------------
# SAVE ADVANCED STATS
# -----------------------------------

def save_advanced_rows(
    rows
):

    connection = connect()

    cursor = connection.cursor()

    processed = 0


    for stat in rows:

        player = stat.get(
            "player",
            {}
        )

        game = stat.get(
            "game",
            {}
        )


        player_id = player.get(
            "id"
        )

        game_id = game.get(
            "id"
        )


        if (
            player_id is None
            or game_id is None
        ):

            continue


        cursor.execute(
            """
            INSERT INTO player_advanced_stats (

                player_id,
                game_id,

                season,
                game_date,
                period,

                pie,

                pace,
                pace_per_40,
                possessions,

                assist_percentage,
                assist_ratio,
                assist_to_turnover,

                turnover_ratio,

                usage_percentage,
                estimated_usage_percentage,

                offensive_rating,
                defensive_rating,
                net_rating,

                estimated_offensive_rating,
                estimated_defensive_rating,
                estimated_net_rating,

                estimated_pace,

                defensive_rebound_percentage,
                offensive_rebound_percentage,
                rebound_percentage,

                effective_field_goal_percentage,
                true_shooting_percentage,

                pct_fga,
                pct_fta,
                pct_points,
                pct_3pa,
                pct_3pm,
                pct_turnovers,

                touches,
                passes,

                speed,
                distance,

                contested_shots,
                deflections,

                fouls_drawn,

                points_paint,
                points_fast_break
            )

            VALUES (

                ?, ?,

                ?, ?, ?,

                ?,

                ?, ?, ?,

                ?, ?, ?,

                ?,

                ?, ?,

                ?, ?, ?,

                ?, ?, ?,

                ?,

                ?, ?, ?,

                ?, ?,

                ?, ?, ?, ?, ?, ?,

                ?, ?,

                ?, ?,

                ?, ?,

                ?,

                ?, ?
            )

            ON CONFLICT(
                player_id,
                game_id,
                period
            )

            DO UPDATE SET

                season =
                    excluded.season,

                game_date =
                    excluded.game_date,

                pie =
                    excluded.pie,

                pace =
                    excluded.pace,

                pace_per_40 =
                    excluded.pace_per_40,

                possessions =
                    excluded.possessions,

                assist_percentage =
                    excluded.assist_percentage,

                assist_ratio =
                    excluded.assist_ratio,

                assist_to_turnover =
                    excluded.assist_to_turnover,

                turnover_ratio =
                    excluded.turnover_ratio,

                usage_percentage =
                    excluded.usage_percentage,

                estimated_usage_percentage =
                    excluded.estimated_usage_percentage,

                offensive_rating =
                    excluded.offensive_rating,

                defensive_rating =
                    excluded.defensive_rating,

                net_rating =
                    excluded.net_rating,

                estimated_offensive_rating =
                    excluded.estimated_offensive_rating,

                estimated_defensive_rating =
                    excluded.estimated_defensive_rating,

                estimated_net_rating =
                    excluded.estimated_net_rating,

                estimated_pace =
                    excluded.estimated_pace,

                defensive_rebound_percentage =
                    excluded.defensive_rebound_percentage,

                offensive_rebound_percentage =
                    excluded.offensive_rebound_percentage,

                rebound_percentage =
                    excluded.rebound_percentage,

                effective_field_goal_percentage =
                    excluded.effective_field_goal_percentage,

                true_shooting_percentage =
                    excluded.true_shooting_percentage,

                pct_fga =
                    excluded.pct_fga,

                pct_fta =
                    excluded.pct_fta,

                pct_points =
                    excluded.pct_points,

                pct_3pa =
                    excluded.pct_3pa,

                pct_3pm =
                    excluded.pct_3pm,

                pct_turnovers =
                    excluded.pct_turnovers,

                touches =
                    excluded.touches,

                passes =
                    excluded.passes,

                speed =
                    excluded.speed,

                distance =
                    excluded.distance,

                contested_shots =
                    excluded.contested_shots,

                deflections =
                    excluded.deflections,

                fouls_drawn =
                    excluded.fouls_drawn,

                points_paint =
                    excluded.points_paint,

                points_fast_break =
                    excluded.points_fast_break
            """,
            (
                player_id,
                game_id,

                game.get("season"),
                game.get("date"),
                stat.get("period", 0),

                stat.get("pie"),

                stat.get("pace"),
                stat.get("pace_per_40"),
                stat.get("possessions"),

                stat.get(
                    "assist_percentage"
                ),

                stat.get(
                    "assist_ratio"
                ),

                stat.get(
                    "assist_to_turnover"
                ),

                stat.get(
                    "turnover_ratio"
                ),

                stat.get(
                    "usage_percentage"
                ),

                stat.get(
                    "estimated_usage_percentage"
                ),

                stat.get(
                    "offensive_rating"
                ),

                stat.get(
                    "defensive_rating"
                ),

                stat.get(
                    "net_rating"
                ),

                stat.get(
                    "estimated_offensive_rating"
                ),

                stat.get(
                    "estimated_defensive_rating"
                ),

                stat.get(
                    "estimated_net_rating"
                ),

                stat.get(
                    "estimated_pace"
                ),

                stat.get(
                    "defensive_rebound_percentage"
                ),

                stat.get(
                    "offensive_rebound_percentage"
                ),

                stat.get(
                    "rebound_percentage"
                ),

                stat.get(
                    "effective_field_goal_percentage"
                ),

                stat.get(
                    "true_shooting_percentage"
                ),

                stat.get("pct_fga"),
                stat.get("pct_fta"),
                stat.get("pct_points"),
                stat.get("pct_3pa"),
                stat.get("pct_3pm"),
                stat.get("pct_turnovers"),

                stat.get("touches"),
                stat.get("passes"),

                stat.get("speed"),
                stat.get("distance"),

                stat.get(
                    "contested_shots"
                ),

                stat.get(
                    "deflections"
                ),

                stat.get(
                    "fouls_drawn"
                ),

                stat.get(
                    "points_paint"
                ),

                stat.get(
                    "points_fast_break"
                )
            )
        )


        processed += 1


    connection.commit()

    connection.close()


    return processed


# -----------------------------------
# SUMMARY
# -----------------------------------

def print_summary():

    connection = connect()

    cursor = connection.cursor()


    cursor.execute(
        """
        SELECT COUNT(*)

        FROM player_advanced_stats
        """
    )

    advanced_rows = (
        cursor.fetchone()[0]
    )


    cursor.execute(
        """
        SELECT COUNT(*)

        FROM advanced_load_status

        WHERE status = 'complete'
        """
    )

    completed_players = (
        cursor.fetchone()[0]
    )


    connection.close()


    print()
    print(
        "ADVANCED DATA SUMMARY"
    )

    print(
        "=" * 60
    )

    print(
        "Advanced player-game rows:",
        advanced_rows
    )

    print(
        "Players completed:",
        completed_players
    )


# -----------------------------------
# RUN
# -----------------------------------

initialize_advanced_tables()


players = get_database_players()


remaining_players = [

    player

    for player in players

    if not is_complete(
        player["player_id"]
    )
]


players_to_load = (
    remaining_players[
        :BATCH_SIZE
    ]
)


print()
print(
    "BALLDONTLIE V2 ADVANCED LOADER"
)

print(
    "=" * 60
)


print(
    "Players in database:",
    len(players)
)

print(
    "Still needing advanced stats:",
    len(remaining_players)
)

print(
    "Loading this batch:",
    len(players_to_load)
)


if len(players_to_load) == 0:

    print()
    print(
        "ALL ADVANCED DATA COMPLETE ✅"
    )

    print_summary()

    raise SystemExit


for number, player in enumerate(
    players_to_load,
    start=1
):

    player_id = (
        player["player_id"]
    )

    player_name = (
        player["player_name"]
    )


    print()
    print(
        f"[{number}/{len(players_to_load)}]"
    )

    print(
        "Loading advanced stats:",
        player_name
    )


    mark_status(
        player_id,
        player_name,
        "loading"
    )


    try:

        rows = (
            get_player_advanced_stats(
                player_id
            )
        )


        print(
            "Advanced rows returned:",
            len(rows)
        )


        processed = (
            save_advanced_rows(
                rows
            )
        )


        mark_status(
            player_id,
            player_name,
            "complete",
            processed
        )


        print(
            "STATUS: COMPLETE ✅"
        )


    except Exception as error:

        mark_status(
            player_id,
            player_name,
            "error",
            0,
            str(error)
        )


        print(
            "STATUS: ERROR ❌"
        )

        print(
            error
        )


print_summary()


print()
print(
    "BATCH COMPLETE ✅"
)

print(
    "Run python load_advanced_stats.py"
)

print(
    "again for the next batch."
)