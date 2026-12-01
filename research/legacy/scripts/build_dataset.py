import csv
import os
import sqlite3
from datetime import datetime


# -----------------------------------
# SETTINGS
# -----------------------------------

DB_NAME = "nba_trader.db"

OUTPUT_FILE = "training_dataset.csv"

# We require at least 20 games BEFORE
# a game can become a training example.
MIN_HISTORY_GAMES = 20


# -----------------------------------
# BASIC HELPERS
# -----------------------------------

def safe_number(value):

    if value is None:
        return 0.0

    try:
        return float(value)

    except (TypeError, ValueError):
        return 0.0


def average(
    games,
    column
):

    if len(games) == 0:
        return 0.0

    values = [
        safe_number(
            game[column]
        )
        for game in games
    ]

    return (
        sum(values)
        / len(values)
    )


def standard_deviation(
    games,
    column
):

    if len(games) < 2:
        return 0.0

    values = [
        safe_number(
            game[column]
        )
        for game in games
    ]

    mean = (
        sum(values)
        / len(values)
    )

    variance = (
        sum(
            (value - mean) ** 2
            for value in values
        )
        / len(values)
    )

    return (
        variance ** 0.5
    )


def parse_date(value):

    date_text = str(value)[:10]

    return datetime.strptime(
        date_text,
        "%Y-%m-%d"
    ).date()


# -----------------------------------
# CHECK DATABASE
# -----------------------------------

if not os.path.exists(
    DB_NAME
):

    raise FileNotFoundError(
        f"{DB_NAME} was not found."
    )


connection = sqlite3.connect(
    DB_NAME
)

connection.row_factory = (
    sqlite3.Row
)

cursor = connection.cursor()


# -----------------------------------
# FIND PLAYERS WITH GAME DATA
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
    "BUILDING MACHINE LEARNING DATASET"
)

print(
    "=" * 60
)

print(
    "Players available:",
    len(player_ids)
)

print(
    "Minimum prior games required:",
    MIN_HISTORY_GAMES
)


dataset = []


# -----------------------------------
# PROCESS EACH PLAYER
# -----------------------------------

for player_number, player_id in enumerate(
    player_ids,
    start=1
):

    cursor.execute(
        """
        SELECT

            player_id,
            game_id,
            season,
            game_date,

            team_id,
            opponent_team_id,
            is_home,
            postseason,

            minutes,

            points,
            rebounds,
            assists,
            threes,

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

        FROM player_game_stats

        WHERE player_id = ?

        AND minutes > 0

        ORDER BY game_date ASC
        """,
        (
            player_id,
        )
    )


    games = (
        cursor.fetchall()
    )


    print(
        f"[{player_number}/{len(player_ids)}]",
        "Player ID:",
        player_id,
        "| Games:",
        len(games)
    )


    # -----------------------------------
    # BUILD ONE ROW PER FUTURE GAME
    # -----------------------------------

    for game_index in range(
        MIN_HISTORY_GAMES,
        len(games)
    ):

        current_game = (
            games[game_index]
        )


        # IMPORTANT:
        # History contains ONLY games
        # BEFORE current_game.
        history = (
            games[:game_index]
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


        # -----------------------------------
        # REST DAYS
        # -----------------------------------

        previous_game = (
            history[-1]
        )


        current_date = parse_date(
            current_game["game_date"]
        )

        previous_date = parse_date(
            previous_game["game_date"]
        )


        date_difference = (
            current_date
            -
            previous_date
        ).days


        # Example:
        # game Jan 1
        # next game Jan 3
        # = 1 full rest day
        rest_days = max(
            date_difference - 1,
            0
        )


        # Long offseason gaps shouldn't
        # appear as "120 rest days".
        rest_days_capped = min(
            rest_days,
            7
        )


        back_to_back = int(
            rest_days == 0
        )


        # -----------------------------------
        # CURRENT-SEASON HISTORY
        # -----------------------------------

        season_history = [

            game

            for game in history

            if (
                game["season"]
                ==
                current_game["season"]
            )
        ]


        # -----------------------------------
        # HISTORY VS CURRENT OPPONENT
        # -----------------------------------

        opponent_history = [

            game

            for game in history

            if (
                game["opponent_team_id"]
                ==
                current_game[
                    "opponent_team_id"
                ]
            )
        ]


        opponent_last_5 = (
            opponent_history[-5:]
        )


        # -----------------------------------
        # SAME HOME/AWAY HISTORY
        # -----------------------------------

        same_location_history = [

            game

            for game in history

            if (
                game["is_home"]
                ==
                current_game["is_home"]
            )
        ]


        same_location_last_20 = (
            same_location_history[-20:]
        )


        # -----------------------------------
        # BUILD FEATURE ROW
        # -----------------------------------

        row = {

            # -------------------------------
            # GAME INFORMATION
            # -------------------------------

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


            # -------------------------------
            # LAST 5
            # -------------------------------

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

            "last5_3pa":
                average(
                    last_5,
                    "fg3a"
                ),

            "last5_fta":
                average(
                    last_5,
                    "fta"
                ),

            "last5_turnovers":
                average(
                    last_5,
                    "turnovers"
                ),


            # -------------------------------
            # LAST 10
            # -------------------------------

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

            "last10_turnovers":
                average(
                    last_10,
                    "turnovers"
                ),

            "last10_steals":
                average(
                    last_10,
                    "steals"
                ),

            "last10_blocks":
                average(
                    last_10,
                    "blocks"
                ),


            # -------------------------------
            # LAST 20
            # -------------------------------

            "last20_ppg":
                average(
                    last_20,
                    "points"
                ),

            "last20_rpg":
                average(
                    last_20,
                    "rebounds"
                ),

            "last20_apg":
                average(
                    last_20,
                    "assists"
                ),

            "last20_3pm":
                average(
                    last_20,
                    "threes"
                ),

            "last20_minutes":
                average(
                    last_20,
                    "minutes"
                ),

            "last20_fga":
                average(
                    last_20,
                    "fga"
                ),

            "last20_3pa":
                average(
                    last_20,
                    "fg3a"
                ),

            "last20_fta":
                average(
                    last_20,
                    "fta"
                ),


            # -------------------------------
            # VOLATILITY
            # -------------------------------

            "points_std_last10":
                standard_deviation(
                    last_10,
                    "points"
                ),

            "points_std_last20":
                standard_deviation(
                    last_20,
                    "points"
                ),

            "minutes_std_last10":
                standard_deviation(
                    last_10,
                    "minutes"
                ),


            # -------------------------------
            # RECENT TREND
            # -------------------------------

            "points_trend_5_vs_20":
                (
                    average(
                        last_5,
                        "points"
                    )
                    -
                    average(
                        last_20,
                        "points"
                    )
                ),

            "minutes_trend_5_vs_20":
                (
                    average(
                        last_5,
                        "minutes"
                    )
                    -
                    average(
                        last_20,
                        "minutes"
                    )
                ),


            # -------------------------------
            # SEASON-TO-DATE
            # -------------------------------

            "season_games_before":
                len(
                    season_history
                ),

            "season_ppg_before":
                average(
                    season_history,
                    "points"
                ),

            "season_rpg_before":
                average(
                    season_history,
                    "rebounds"
                ),

            "season_apg_before":
                average(
                    season_history,
                    "assists"
                ),

            "season_minutes_before":
                average(
                    season_history,
                    "minutes"
                ),


            # -------------------------------
            # OPPONENT HISTORY
            # -------------------------------

            "games_vs_opponent_before":
                len(
                    opponent_history
                ),

            "opp_last5_ppg":
                average(
                    opponent_last_5,
                    "points"
                ),

            "opp_last5_rpg":
                average(
                    opponent_last_5,
                    "rebounds"
                ),

            "opp_last5_apg":
                average(
                    opponent_last_5,
                    "assists"
                ),

            "opp_last5_3pm":
                average(
                    opponent_last_5,
                    "threes"
                ),


            # -------------------------------
            # HOME / AWAY HISTORY
            # -------------------------------

            "same_location_ppg_last20":
                average(
                    same_location_last_20,
                    "points"
                ),

            "same_location_minutes_last20":
                average(
                    same_location_last_20,
                    "minutes"
                ),


            # -------------------------------
            # TARGETS
            #
            # These ARE from the current
            # game because these are what
            # the model will try to predict.
            # -------------------------------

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


            # Common point thresholds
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


        dataset.append(
            row
        )


# -----------------------------------
# FINISH DATABASE CONNECTION
# -----------------------------------

connection.close()


# -----------------------------------
# MAKE SURE DATASET EXISTS
# -----------------------------------

if len(dataset) == 0:

    print()
    print(
        "❌ No training rows were created."
    )

    print(
        "You may need more historical games."
    )

    raise SystemExit


# -----------------------------------
# SAVE CSV
# -----------------------------------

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

print()
print(
    "=" * 60
)

print(
    "DATASET COMPLETE ✅"
)

print(
    "Training rows created:",
    len(dataset)
)

print(
    "Features / columns:",
    len(fieldnames)
)

print(
    "Saved as:",
    OUTPUT_FILE
)


print()
print(
    "NO-LEAKAGE CHECK ✅"
)

print(
    "Each row uses only games played"
)

print(
    "BEFORE its target game."
)


print()
print(
    "EXAMPLE TRAINING ROW"
)

print(
    "-" * 60
)


example = dataset[0]


print(
    "Player ID:",
    example["player_id"]
)

print(
    "Game date:",
    example["game_date"]
)

print(
    "Last 5 PPG:",
    round(
        example["last5_ppg"],
        2
    )
)

print(
    "Last 10 PPG:",
    round(
        example["last10_ppg"],
        2
    )
)

print(
    "Last 20 PPG:",
    round(
        example["last20_ppg"],
        2
    )
)

print(
    "Target points:",
    example["target_points"]
)

print(
    "25+ points:",
    example["target_25_plus"]
)