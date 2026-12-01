import os
import sqlite3
from datetime import datetime

import pandas as pd


# ============================================================
# SETTINGS
# ============================================================

DB_NAME = "nba_trader.db"

# We only use this file to verify the exact feature names/order
# expected by the V3 model.
from nba_platform.config import legacy_v3_dataset

SCHEMA_FILE = legacy_v3_dataset()

PREVIEW_FILE = "pregame_features_preview.csv"


ADVANCED_COLUMNS = [
    "pace",
    "possessions",

    "usage_percentage",
    "estimated_usage_percentage",

    "offensive_rating",
    "defensive_rating",
    "net_rating",

    "estimated_pace",

    "true_shooting_percentage",
    "effective_field_goal_percentage",

    "assist_percentage",
    "rebound_percentage",

    "pct_fga",
    "pct_fta",
    "pct_points",
    "pct_3pa",
    "pct_3pm",

    "touches",
    "passes",

    "fouls_drawn",
    "points_paint",
    "points_fast_break"
]


TARGET_COLUMNS = [
    "target_points",
    "target_rebounds",
    "target_assists",
    "target_threes",

    "target_20_plus",
    "target_25_plus",
    "target_30_plus"
]


# ============================================================
# HELPERS
# ============================================================

def parse_date(value):

    return datetime.strptime(
        str(value)[:10],
        "%Y-%m-%d"
    ).date()


def to_float(value):

    if value is None:
        return None

    try:
        return float(value)

    except (
        TypeError,
        ValueError
    ):
        return None


def numeric_values(
    games,
    column
):

    values = []

    for game in games:

        value = game.get(
            column
        )

        value = to_float(
            value
        )

        if value is not None:

            values.append(
                value
            )

    return values


def average(
    games,
    column
):

    values = numeric_values(
        games,
        column
    )

    if len(values) == 0:

        return None

    return (
        sum(values)
        /
        len(values)
    )


def stddev(
    games,
    column
):

    values = numeric_values(
        games,
        column
    )

    if len(values) < 2:

        return None

    mean = (
        sum(values)
        /
        len(values)
    )

    variance = (

        sum(

            (
                value
                -
                mean
            ) ** 2

            for value in values
        )

        /
        len(values)
    )

    return (
        variance ** 0.5
    )


def mean_ignore_none(
    *values
):

    usable = [

        float(value)

        for value in values

        if value is not None
    ]

    if not usable:

        return None

    return (
        sum(usable)
        /
        len(usable)
    )


def calculate_rest_days(
    history,
    current_date
):

    if not history:

        return None

    previous_date = (
        history[-1][
            "date"
        ]
    )

    rest_days = max(

        (
            current_date
            -
            previous_date
        ).days
        -
        1,

        0
    )

    return min(
        rest_days,
        7
    )


# ============================================================
# DATABASE HELPERS
# ============================================================

def get_latest_team_id(
    cursor,
    player_id,
    before_date
):

    cursor.execute(
        """
        SELECT team_id

        FROM player_game_stats

        WHERE player_id = ?

        AND date(game_date) < date(?)

        ORDER BY
            game_date DESC,
            game_id DESC

        LIMIT 1
        """,

        (
            player_id,
            before_date
        )
    )

    result = cursor.fetchone()

    if result is None:

        return None

    return int(
        result["team_id"]
    )


# ============================================================
# PLAYER HISTORY
# ============================================================

def load_player_history(
    cursor,
    player_id,
    upcoming_date
):

    cursor.execute(
        """
        SELECT

            g.player_id,
            g.game_id,
            g.season,
            g.game_date,

            g.team_id,
            g.opponent_team_id,
            g.is_home,
            g.postseason,

            g.minutes,

            g.points,
            g.rebounds,
            g.assists,
            g.threes,

            g.fga,
            g.fg3a,
            g.fta,

            g.turnovers,
            g.steals,
            g.blocks,

            a.pace,
            a.possessions,

            a.usage_percentage,
            a.estimated_usage_percentage,

            a.offensive_rating,
            a.defensive_rating,
            a.net_rating,

            a.estimated_pace,

            a.true_shooting_percentage,
            a.effective_field_goal_percentage,

            a.assist_percentage,
            a.rebound_percentage,

            a.pct_fga,
            a.pct_fta,
            a.pct_points,
            a.pct_3pa,
            a.pct_3pm,

            a.touches,
            a.passes,

            a.fouls_drawn,
            a.points_paint,
            a.points_fast_break

        FROM player_game_stats g

        LEFT JOIN player_advanced_stats a

            ON g.player_id = a.player_id

            AND g.game_id = a.game_id

            AND a.period = 0

        WHERE g.player_id = ?

        AND g.minutes > 0

        AND date(g.game_date) < date(?)

        ORDER BY
            g.game_date ASC,
            g.game_id ASC
        """,

        (
            player_id,
            upcoming_date
        )
    )

    return [

        dict(row)

        for row in cursor.fetchall()
    ]


# ============================================================
# TEAM HISTORY
# ============================================================

def load_team_history(
    cursor
):

    cursor.execute(
        """
        SELECT

            g.game_id,
            g.season,
            g.game_date,

            g.team_id,
            g.opponent_team_id,

            g.is_home,

            g.home_team_score,
            g.visitor_team_score,

            AVG(
                a.pace
            ) AS team_game_pace

        FROM player_game_stats g

        LEFT JOIN player_advanced_stats a

            ON g.player_id = a.player_id

            AND g.game_id = a.game_id

            AND a.period = 0

        WHERE g.minutes > 0

        GROUP BY

            g.game_id,
            g.season,
            g.game_date,

            g.team_id,
            g.opponent_team_id,

            g.is_home,

            g.home_team_score,
            g.visitor_team_score

        ORDER BY

            g.game_date ASC,
            g.game_id ASC,
            g.team_id ASC
        """
    )

    team_history = {}

    for row in cursor.fetchall():

        row = dict(
            row
        )

        team_id = int(
            row[
                "team_id"
            ]
        )

        is_home = int(
            row[
                "is_home"
            ]
            or 0
        )

        if is_home == 1:

            team_points = to_float(
                row[
                    "home_team_score"
                ]
            )

            points_allowed = to_float(
                row[
                    "visitor_team_score"
                ]
            )

        else:

            team_points = to_float(
                row[
                    "visitor_team_score"
                ]
            )

            points_allowed = to_float(
                row[
                    "home_team_score"
                ]
            )

        game = {

            "date":
                parse_date(
                    row[
                        "game_date"
                    ]
                ),

            "season":
                int(
                    row[
                        "season"
                    ]
                ),

            "points":
                team_points,

            "points_allowed":
                points_allowed,

            "pace":
                to_float(
                    row[
                        "team_game_pace"
                    ]
                )
        }

        if team_id not in team_history:

            team_history[
                team_id
            ] = []

        team_history[
            team_id
        ].append(
            game
        )

    return team_history


# ============================================================
# BUILD ONE UPCOMING-GAME FEATURE ROW
# ============================================================

def build_pregame_features(

    player_id,

    opponent_team_id,

    game_date,

    season,

    is_home,

    team_id=None,

    postseason=0,
    *,
    db_path=None,
    expected_columns=None,
    team_histories=None,
    write_preview=True
):

    # --------------------------------------------------------
    # CHECK FILES
    # --------------------------------------------------------

    database_path = db_path or DB_NAME

    if not os.path.exists(
        database_path
    ):

        raise FileNotFoundError(
            f"{database_path} not found."
        )


    if expected_columns is None and not os.path.exists(
        SCHEMA_FILE
    ):

        raise FileNotFoundError(
            f"{SCHEMA_FILE} not found."
        )


    current_date = parse_date(
        game_date
    )


    # --------------------------------------------------------
    # DATABASE
    # --------------------------------------------------------

    connection = sqlite3.connect(
        database_path
    )

    connection.row_factory = (
        sqlite3.Row
    )

    cursor = connection.cursor()


    # --------------------------------------------------------
    # TEAM ID
    # --------------------------------------------------------

    if team_id is None:

        team_id = get_latest_team_id(

            cursor,

            player_id,

            game_date
        )


    if team_id is None:

        connection.close()

        raise RuntimeError(
            "Could not determine player's team."
        )


    print()
    print(
        "BUILDING UPCOMING PREGAME FEATURES"
    )

    print(
        "=" * 70
    )

    print(
        "Player ID:",
        player_id
    )

    print(
        "Team ID:",
        team_id
    )

    print(
        "Opponent ID:",
        opponent_team_id
    )

    print(
        "Game date:",
        current_date
    )

    print(
        "Season:",
        season
    )


    # --------------------------------------------------------
    # PLAYER HISTORY
    # --------------------------------------------------------

    history = load_player_history(

        cursor,

        player_id,

        game_date
    )


    if len(history) < 20:

        connection.close()

        raise RuntimeError(

            "Player does not have at least "
            "20 historical games in database."
        )


    last_3 = (
        history[-3:]
    )

    last_5 = (
        history[-5:]
    )

    last_10 = (
        history[-10:]
    )

    last_20 = (
        history[-20:]
    )


    previous_game = (
        history[-1]
    )


    previous_date = parse_date(

        previous_game[
            "game_date"
        ]
    )


    rest_days = max(

        (
            current_date
            -
            previous_date
        ).days
        -
        1,

        0
    )


    rest_days_capped = min(
        rest_days,
        7
    )


    back_to_back = int(
        rest_days == 0
    )


    # --------------------------------------------------------
    # SEASON HISTORY
    # --------------------------------------------------------

    season_history = [

        game

        for game in history

        if int(
            game[
                "season"
            ]
        )
        ==
        int(
            season
        )
    ]


    # --------------------------------------------------------
    # PLAYER VS THIS OPPONENT
    # --------------------------------------------------------

    opponent_history = [

        game

        for game in history

        if int(
            game[
                "opponent_team_id"
            ]
        )
        ==
        int(
            opponent_team_id
        )
    ]


    opponent_last_5 = (
        opponent_history[-5:]
    )


    # --------------------------------------------------------
    # LOAD TEAM HISTORIES
    # --------------------------------------------------------

    all_team_history = (team_histories if team_histories is not None
                        else load_team_history(cursor))


    connection.close()


    # --------------------------------------------------------
    # CURRENT TEAM HISTORY
    #
    # Same season and strictly before upcoming game.
    # --------------------------------------------------------

    team_history = [

        game

        for game in all_team_history.get(
            int(team_id),
            []
        )

        if (

            game["date"]
            <
            current_date

            and

            int(
                game[
                    "season"
                ]
            )
            ==
            int(
                season
            )
        )
    ]


    # --------------------------------------------------------
    # OPPONENT TEAM HISTORY
    # --------------------------------------------------------

    opponent_team_history = [

        game

        for game in all_team_history.get(
            int(
                opponent_team_id
            ),
            []
        )

        if (

            game["date"]
            <
            current_date

            and

            int(
                game[
                    "season"
                ]
            )
            ==
            int(
                season
            )
        )
    ]


    team_last5 = (
        team_history[-5:]
    )

    team_last10 = (
        team_history[-10:]
    )


    opponent_team_last5 = (
        opponent_team_history[-5:]
    )

    opponent_team_last10 = (
        opponent_team_history[-10:]
    )


    team_rest_days = (
        calculate_rest_days(
            team_history,
            current_date
        )
    )


    opponent_rest_days = (
        calculate_rest_days(
            opponent_team_history,
            current_date
        )
    )


    team_back_to_back = (

        None

        if team_rest_days is None

        else int(
            team_rest_days == 0
        )
    )


    opponent_back_to_back = (

        None

        if opponent_rest_days is None

        else int(
            opponent_rest_days == 0
        )
    )


    # ========================================================
    # BASIC V3 FEATURE ROW
    # ========================================================

    row = {

        # ----------------------------------------------------
        # IDENTIFIERS / GAME CONTEXT
        # ----------------------------------------------------

        "player_id":
            int(
                player_id
            ),

        "season":
            int(
                season
            ),

        "game_date":
            str(
                current_date
            ),

        "team_id":
            int(
                team_id
            ),

        "opponent_team_id":
            int(
                opponent_team_id
            ),

        "is_home":
            int(
                is_home
            ),

        "postseason":
            int(
                postseason
            ),

        "rest_days":
            rest_days_capped,

        "back_to_back":
            back_to_back,

        "games_before":
            len(
                history
            ),


        # ----------------------------------------------------
        # LAST 5
        # ----------------------------------------------------

        "last5_ppg":
            average(
                last_5,
                "points"
            ),

        "last5_rpg":
            average(
                last_5,
                "rebounds"
            ),

        "last5_apg":
            average(
                last_5,
                "assists"
            ),

        "last5_3pm":
            average(
                last_5,
                "threes"
            ),

        "last5_minutes":
            average(
                last_5,
                "minutes"
            ),

        "last5_fga":
            average(
                last_5,
                "fga"
            ),


        # ----------------------------------------------------
        # LAST 10
        # ----------------------------------------------------

        "last10_ppg":
            average(
                last_10,
                "points"
            ),

        "last10_rpg":
            average(
                last_10,
                "rebounds"
            ),

        "last10_apg":
            average(
                last_10,
                "assists"
            ),

        "last10_3pm":
            average(
                last_10,
                "threes"
            ),

        "last10_minutes":
            average(
                last_10,
                "minutes"
            ),

        "last10_fga":
            average(
                last_10,
                "fga"
            ),

        "last10_3pa":
            average(
                last_10,
                "fg3a"
            ),

        "last10_fta":
            average(
                last_10,
                "fta"
            ),


        # ----------------------------------------------------
        # LAST 20 / VOLATILITY
        # ----------------------------------------------------

        "last20_ppg":
            average(
                last_20,
                "points"
            ),

        "last20_minutes":
            average(
                last_20,
                "minutes"
            ),

        "points_std_last10":
            stddev(
                last_10,
                "points"
            ),

        "minutes_std_last10":
            stddev(
                last_10,
                "minutes"
            ),


        # ----------------------------------------------------
        # PLAYER TRENDS
        # ----------------------------------------------------

        "points_trend_5_vs_20":
            (
                (
                    average(
                        last_5,
                        "points"
                    )
                    or 0
                )

                -

                (
                    average(
                        last_20,
                        "points"
                    )
                    or 0
                )
            ),

        "minutes_trend_5_vs_20":
            (
                (
                    average(
                        last_5,
                        "minutes"
                    )
                    or 0
                )

                -

                (
                    average(
                        last_20,
                        "minutes"
                    )
                    or 0
                )
            ),


        # ----------------------------------------------------
        # SEASON TO DATE
        # ----------------------------------------------------

        "season_games_before":
            len(
                season_history
            ),

        "season_ppg_before":
            average(
                season_history,
                "points"
            ),

        "season_minutes_before":
            average(
                season_history,
                "minutes"
            ),


        # ----------------------------------------------------
        # PLAYER VS OPPONENT
        # ----------------------------------------------------

        "games_vs_opponent_before":
            len(
                opponent_history
            ),

        "opp_last5_ppg":
            average(
                opponent_last_5,
                "points"
            ),

        "opp_last5_minutes":
            average(
                opponent_last_5,
                "minutes"
            ),


        # ====================================================
        # REAL V3 CONTEXT FEATURES
        # ====================================================

        "last3_minutes":
            average(
                last_3,
                "minutes"
            ),

        "minutes_trend_3_vs_10":
            (
                (
                    average(
                        last_3,
                        "minutes"
                    )
                    or 0
                )

                -

                (
                    average(
                        last_10,
                        "minutes"
                    )
                    or 0
                )
            ),

        "team_games_before":
            len(
                team_history
            ),

        "opponent_team_games_before":
            len(
                opponent_team_history
            ),

        "team_last5_points":
            average(
                team_last5,
                "points"
            ),

        "team_last10_points":
            average(
                team_last10,
                "points"
            ),

        "opponent_last5_points_allowed":
            average(
                opponent_team_last5,
                "points_allowed"
            ),

        "opponent_last10_points_allowed":
            average(
                opponent_team_last10,
                "points_allowed"
            ),

        "team_last5_pace":
            average(
                team_last5,
                "pace"
            ),

        "team_last10_pace":
            average(
                team_last10,
                "pace"
            ),

        "opponent_last5_pace":
            average(
                opponent_team_last5,
                "pace"
            ),

        "opponent_last10_pace":
            average(
                opponent_team_last10,
                "pace"
            ),

        "team_rest_days":
            team_rest_days,

        "opponent_rest_days":
            opponent_rest_days,

        "team_back_to_back":
            team_back_to_back,

        "opponent_back_to_back":
            opponent_back_to_back
    }


    # --------------------------------------------------------
    # MATCHUP COMBINATION FEATURES
    # --------------------------------------------------------

    row[
        "matchup_points_context_last10"
    ] = mean_ignore_none(

        row[
            "team_last10_points"
        ],

        row[
            "opponent_last10_points_allowed"
        ]
    )


    row[
        "matchup_pace_context_last10"
    ] = mean_ignore_none(

        row[
            "team_last10_pace"
        ],

        row[
            "opponent_last10_pace"
        ]
    )


    # ========================================================
    # ADVANCED ROLLING FEATURES
    # ========================================================

    for column in ADVANCED_COLUMNS:

        row[
            f"last5_{column}"
        ] = average(

            last_5,

            column
        )


        row[
            f"last10_{column}"
        ] = average(

            last_10,

            column
        )


        row[
            f"last20_{column}"
        ] = average(

            last_20,

            column
        )


    # ========================================================
    # VERIFY AGAINST TRAINING DATASET
    # ========================================================

    if expected_columns is None:
        schema = pd.read_csv(SCHEMA_FILE, nrows=0)
        expected_columns = [column for column in schema.columns
                            if not column.startswith("target_") and column != "game_date"]
    if any(column.startswith("target_") or column == "game_date" for column in expected_columns):
        raise ValueError("Target/date columns are not valid model inputs")

    missing_columns = [

        column

        for column in expected_columns

        if column not in row
    ]


    if missing_columns:

        print()
        print(
            "MISSING MODEL FEATURES ❌"
        )

        for column in missing_columns:

            print(
                column
            )

        raise RuntimeError(
            "Pregame feature row does not "
            "match V3 training schema."
        )


    # --------------------------------------------------------
    # BUILD FINAL MODEL INPUT
    # --------------------------------------------------------

    model_row = {

        column:
            row.get(
                column
            )

        for column in expected_columns
    }


    feature_frame = pd.DataFrame(
        [
            model_row
        ]
    )


    # --------------------------------------------------------
    # PREVIEW
    # --------------------------------------------------------

    preview_row = dict(
        row
    )


    if write_preview:
        pd.DataFrame(
            [
                preview_row
            ]
        ).to_csv(

            PREVIEW_FILE,

            index=False
        )



    print()
    print(
        "PREGAME FEATURE BUILD COMPLETE ✅"
    )

    print(
        "Historical player games:",
        len(history)
    )

    print(
        "Current-season player games:",
        len(
            season_history
        )
    )

    print(
        "Team games this season:",
        len(
            team_history
        )
    )

    print(
        "Opponent games this season:",
        len(
            opponent_team_history
        )
    )

    print()
    print(
        "Last-5 PPG:",
        round(
            row[
                "last5_ppg"
            ],
            2
        )
    )

    print(
        "Last-10 PPG:",
        round(
            row[
                "last10_ppg"
            ],
            2
        )
    )

    print(
        "Last-5 minutes:",
        round(
            row[
                "last5_minutes"
            ],
            2
        )
    )

    print(
        "Last-10 minutes:",
        round(
            row[
                "last10_minutes"
            ],
            2
        )
    )

    print()
    print(
        "Model input features:",
        len(
            feature_frame.columns
        )
    )

    print(
        "Saved preview as:",
        PREVIEW_FILE
    )

    return feature_frame


# ============================================================
# MANUAL TEST
# ============================================================

if __name__ == "__main__":

    print()
    print(
        "PREGAME FEATURE BUILDER TEST"
    )

    print(
        "=" * 70
    )


    player_id = int(
        input(
            "Player ID: "
        )
    )


    opponent_team_id = int(
        input(
            "Opponent team ID: "
        )
    )


    game_date = input(
        "Upcoming game date (YYYY-MM-DD): "
    ).strip()


    season = int(
        input(
            "NBA season year (example 2026): "
        )
    )


    is_home = int(
        input(
            "Is player home? (1=yes, 0=no): "
        )
    )


    team_input = input(
        "Team ID "
        "(press Enter to use player's latest team): "
    ).strip()


    if team_input == "":

        team_id = None

    else:

        team_id = int(
            team_input
        )


    build_pregame_features(

        player_id=player_id,

        opponent_team_id=opponent_team_id,

        game_date=game_date,

        season=season,

        is_home=is_home,

        team_id=team_id,

        postseason=0
    )
