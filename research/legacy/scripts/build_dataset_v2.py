import csv
import os
import sqlite3
from datetime import datetime


# -----------------------------------
# SETTINGS
# -----------------------------------

DB_NAME = "nba_trader.db"

OUTPUT_FILE = (
    "training_dataset_v2.csv"
)

MIN_HISTORY_GAMES = 20


# -----------------------------------
# HELPERS
# -----------------------------------

def parse_date(value):

    return datetime.strptime(
        str(value)[:10],
        "%Y-%m-%d"
    ).date()


def numeric_values(
    games,
    column
):

    values = []


    for game in games:

        value = game[column]


        if value is None:

            continue


        try:

            values.append(
                float(value)
            )

        except (
            TypeError,
            ValueError
        ):

            pass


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
        / len(values)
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
        / len(values)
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

        / len(values)
    )


    return (
        variance ** 0.5
    )


# -----------------------------------
# DATABASE
# -----------------------------------

if not os.path.exists(
    DB_NAME
):

    raise FileNotFoundError(
        f"{DB_NAME} not found."
    )


connection = sqlite3.connect(
    DB_NAME
)

connection.row_factory = (
    sqlite3.Row
)

cursor = connection.cursor()


# -----------------------------------
# GET PLAYERS
# -----------------------------------

cursor.execute(
    """
    SELECT DISTINCT player_id

    FROM player_game_stats

    WHERE minutes > 0

    ORDER BY player_id
    """
)


player_ids = [

    row["player_id"]

    for row in cursor.fetchall()
]


print()
print(
    "BUILDING V2 ML DATASET"
)

print(
    "=" * 60
)

print(
    "Players:",
    len(player_ids)
)


dataset = []


# -----------------------------------
# ADVANCED FEATURES
# -----------------------------------

advanced_columns = [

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


# -----------------------------------
# PROCESS PLAYERS
# -----------------------------------

for player_number, player_id in enumerate(
    player_ids,
    start=1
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

            ON
                g.player_id =
                a.player_id

            AND
                g.game_id =
                a.game_id

            AND
                a.period = 0

        WHERE
            g.player_id = ?

        AND
            g.minutes > 0

        ORDER BY
            g.game_date ASC
        """,
        (
            player_id,
        )
    )


    games = cursor.fetchall()


    print(
        f"[{player_number}/{len(player_ids)}]",
        "Player:",
        player_id,
        "| Games:",
        len(games)
    )


    for game_index in range(
        MIN_HISTORY_GAMES,
        len(games)
    ):

        current_game = (
            games[
                game_index
            ]
        )


        # THIS IS THE IMPORTANT
        # NO-LEAKAGE RULE:
        history = (
            games[
                :game_index
            ]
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


        current_date = parse_date(
            current_game[
                "game_date"
            ]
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


        season_history = [

            game

            for game in history

            if (
                game["season"]
                ==
                current_game[
                    "season"
                ]
            )
        ]


        opponent_history = [

            game

            for game in history

            if (
                game[
                    "opponent_team_id"
                ]
                ==
                current_game[
                    "opponent_team_id"
                ]
            )
        ]


        opponent_last_5 = (
            opponent_history[-5:]
        )


        row = {

            # --------------------------------
            # IDENTIFIERS
            # --------------------------------

            "player_id":
                current_game[
                    "player_id"
                ],

            "season":
                current_game[
                    "season"
                ],

            "game_date":
                current_game[
                    "game_date"
                ],

            "team_id":
                current_game[
                    "team_id"
                ],

            "opponent_team_id":
                current_game[
                    "opponent_team_id"
                ],

            "is_home":
                current_game[
                    "is_home"
                ],

            "postseason":
                current_game[
                    "postseason"
                ],

            "rest_days":
                rest_days_capped,

            "back_to_back":
                back_to_back,

            "games_before":
                len(history),


            # --------------------------------
            # BASIC LAST-5
            # --------------------------------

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


            # --------------------------------
            # BASIC LAST-10
            # --------------------------------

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


            # --------------------------------
            # BASIC LAST-20
            # --------------------------------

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


            # --------------------------------
            # TRENDS
            # --------------------------------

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


            # --------------------------------
            # SEASON TO DATE
            # --------------------------------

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


            # --------------------------------
            # OPPONENT HISTORY
            # --------------------------------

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


            # --------------------------------
            # TARGETS
            # --------------------------------

            "target_points":
                current_game[
                    "points"
                ],

            "target_rebounds":
                current_game[
                    "rebounds"
                ],

            "target_assists":
                current_game[
                    "assists"
                ],

            "target_threes":
                current_game[
                    "threes"
                ],

            "target_20_plus":
                int(
                    current_game[
                        "points"
                    ]
                    >= 20
                ),

            "target_25_plus":
                int(
                    current_game[
                        "points"
                    ]
                    >= 25
                ),

            "target_30_plus":
                int(
                    current_game[
                        "points"
                    ]
                    >= 30
                )
        }


        # --------------------------------
        # ADVANCED ROLLING FEATURES
        # --------------------------------

        for column in advanced_columns:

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


        dataset.append(
            row
        )


connection.close()


# -----------------------------------
# SAVE DATASET
# -----------------------------------

if len(dataset) == 0:

    raise RuntimeError(
        "No V2 training rows created."
    )


fieldnames = list(
    dataset[0].keys()
)


with open(
    OUTPUT_FILE,
    "w",
    newline="",
    encoding="utf-8"
) as csv_file:

    writer = csv.DictWriter(
        csv_file,
        fieldnames=fieldnames
    )

    writer.writeheader()

    writer.writerows(
        dataset
    )


# -----------------------------------
# SUMMARY
# -----------------------------------

advanced_feature_count = (
    len(
        advanced_columns
    )
    * 3
)


print()
print(
    "=" * 60
)

print(
    "V2 DATASET COMPLETE ✅"
)

print(
    "Training rows:",
    len(dataset)
)

print(
    "Total columns:",
    len(fieldnames)
)

print(
    "New rolling advanced features:",
    advanced_feature_count
)

print(
    "Saved as:",
    OUTPUT_FILE
)

print()
print(
    "NO-LEAKAGE RULE PRESERVED ✅"
)