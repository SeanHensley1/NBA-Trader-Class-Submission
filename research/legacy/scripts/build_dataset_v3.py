import csv
import os
import sqlite3
from collections import defaultdict
from datetime import datetime

DB_NAME = "nba_trader.db"
V2_FILE = "training_dataset_v2.csv"
OUTPUT_FILE = "training_dataset_v3.csv"

NEW_COLUMNS = [
    "last3_minutes",
    "minutes_trend_3_vs_10",
    "team_games_before",
    "opponent_team_games_before",
    "team_last5_points",
    "team_last10_points",
    "opponent_last5_points_allowed",
    "opponent_last10_points_allowed",
    "team_last5_pace",
    "team_last10_pace",
    "opponent_last5_pace",
    "opponent_last10_pace",
    "team_rest_days",
    "opponent_rest_days",
    "team_back_to_back",
    "opponent_back_to_back",
    "matchup_points_context_last10",
    "matchup_pace_context_last10",
]


def parse_date(value):
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def to_float(value):
    if value is None:
        return None

    if isinstance(value, str):
        value = value.strip()

        if value == "":
            return None

    try:
        return float(value)

    except (TypeError, ValueError):
        return None


def average_rows(rows, key):
    values = [
        to_float(row.get(key))
        for row in rows
    ]

    values = [
        value
        for value in values
        if value is not None
    ]

    if not values:
        return None

    return sum(values) / len(values)


def mean_ignore_none(*values):
    values = [
        float(value)
        for value in values
        if value is not None
    ]

    if not values:
        return None

    return sum(values) / len(values)


def calculate_rest_days(history, current_date):
    if not history:
        return None

    previous_date = history[-1]["date"]

    rest_days = max(
        (current_date - previous_date).days - 1,
        0
    )

    return min(rest_days, 7)


def clean_for_csv(value):
    return "" if value is None else value


# --------------------------------------------------
# CHECK INPUTS
# --------------------------------------------------

for required_file in [
    DB_NAME,
    V2_FILE
]:
    if not os.path.exists(required_file):
        raise FileNotFoundError(
            f"{required_file} not found."
        )


# --------------------------------------------------
# LOAD V2
# --------------------------------------------------

print()
print("LOADING V2 DATASET")
print("=" * 70)

with open(
    V2_FILE,
    "r",
    newline="",
    encoding="utf-8"
) as csv_file:

    reader = csv.DictReader(csv_file)

    v2_fieldnames = list(
        reader.fieldnames
    )

    rows = list(reader)


print(
    "V2 rows:",
    len(rows)
)

print(
    "V2 columns:",
    len(v2_fieldnames)
)


# --------------------------------------------------
# OPEN DATABASE
# --------------------------------------------------

connection = sqlite3.connect(
    DB_NAME
)

connection.row_factory = sqlite3.Row

cursor = connection.cursor()


# --------------------------------------------------
# BUILD PLAYER MINUTES HISTORY
# --------------------------------------------------

print()
print("BUILDING PLAYER MINUTES HISTORY")
print("=" * 70)

cursor.execute(
    """
    SELECT
        player_id,
        game_id,
        game_date,
        minutes

    FROM player_game_stats

    WHERE minutes > 0

    ORDER BY
        player_id ASC,
        game_date ASC,
        game_id ASC
    """
)


player_history = defaultdict(list)


for game in cursor.fetchall():

    player_history[
        game["player_id"]
    ].append(
        {
            "date":
                parse_date(
                    game["game_date"]
                ),

            "minutes":
                to_float(
                    game["minutes"]
                ),
        }
    )


print(
    "Players with minutes history:",
    len(player_history)
)


# --------------------------------------------------
# BUILD TEAM / OPPONENT HISTORY
# --------------------------------------------------

print()
print("BUILDING TEAM / OPPONENT HISTORY")
print("=" * 70)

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

        AVG(a.pace) AS team_game_pace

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


team_history = defaultdict(list)

team_game_count = 0


for game in cursor.fetchall():

    team_game_count += 1

    is_home = int(
        game["is_home"]
        or 0
    )


    if is_home == 1:

        team_points = to_float(
            game["home_team_score"]
        )

        points_allowed = to_float(
            game["visitor_team_score"]
        )

    else:

        team_points = to_float(
            game["visitor_team_score"]
        )

        points_allowed = to_float(
            game["home_team_score"]
        )


    team_history[
        game["team_id"]
    ].append(
        {
            "date":
                parse_date(
                    game["game_date"]
                ),

            "season":
                str(
                    game["season"]
                ),

            "points":
                team_points,

            "points_allowed":
                points_allowed,

            "pace":
                to_float(
                    game["team_game_pace"]
                ),
        }
    )


connection.close()


print(
    "Team-game rows:",
    team_game_count
)

print(
    "Teams found:",
    len(team_history)
)


# --------------------------------------------------
# ADD REAL V3 FEATURES
# --------------------------------------------------

print()
print("ADDING REAL V3 CONTEXT FEATURES")
print("=" * 70)


coverage = {
    column: 0
    for column in NEW_COLUMNS
}


for row_number, row in enumerate(
    rows,
    start=1
):

    current_date = parse_date(
        row["game_date"]
    )

    player_id = int(
        row["player_id"]
    )

    team_id = int(
        row["team_id"]
    )

    opponent_team_id = int(
        row["opponent_team_id"]
    )

    season = str(
        row["season"]
    )


    # --------------------------------------------------
    # PLAYER ROLE / MINUTES
    # Strictly BEFORE target game
    # --------------------------------------------------

    prior_player_games = [

        game

        for game in player_history.get(
            player_id,
            []
        )

        if game["date"] < current_date
    ]


    last3_minutes = average_rows(
        prior_player_games[-3:],
        "minutes"
    )


    last10_minutes = to_float(
        row.get(
            "last10_minutes"
        )
    )


    minutes_trend_3_vs_10 = (

        None

        if (
            last3_minutes is None
            or
            last10_minutes is None
        )

        else (
            last3_minutes
            -
            last10_minutes
        )
    )


    # --------------------------------------------------
    # TEAM HISTORY
    # Same season + strictly BEFORE target game
    # --------------------------------------------------

    prior_team_games = [

        game

        for game in team_history.get(
            team_id,
            []
        )

        if (
            game["date"] < current_date

            and

            game["season"] == season
        )
    ]


    prior_opponent_games = [

        game

        for game in team_history.get(
            opponent_team_id,
            []
        )

        if (
            game["date"] < current_date

            and

            game["season"] == season
        )
    ]


    team_last5 = (
        prior_team_games[-5:]
    )

    team_last10 = (
        prior_team_games[-10:]
    )

    opponent_last5 = (
        prior_opponent_games[-5:]
    )

    opponent_last10 = (
        prior_opponent_games[-10:]
    )


    # --------------------------------------------------
    # TEAM OFFENSE
    # --------------------------------------------------

    team_last5_points = average_rows(
        team_last5,
        "points"
    )

    team_last10_points = average_rows(
        team_last10,
        "points"
    )


    # --------------------------------------------------
    # OPPONENT DEFENSE
    # --------------------------------------------------

    opponent_last5_points_allowed = (
        average_rows(
            opponent_last5,
            "points_allowed"
        )
    )

    opponent_last10_points_allowed = (
        average_rows(
            opponent_last10,
            "points_allowed"
        )
    )


    # --------------------------------------------------
    # PACE
    # --------------------------------------------------

    team_last5_pace = average_rows(
        team_last5,
        "pace"
    )

    team_last10_pace = average_rows(
        team_last10,
        "pace"
    )

    opponent_last5_pace = average_rows(
        opponent_last5,
        "pace"
    )

    opponent_last10_pace = average_rows(
        opponent_last10,
        "pace"
    )


    # --------------------------------------------------
    # REST / BACK-TO-BACK
    # --------------------------------------------------

    team_rest_days = calculate_rest_days(
        prior_team_games,
        current_date
    )

    opponent_rest_days = (
        calculate_rest_days(
            prior_opponent_games,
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


    # --------------------------------------------------
    # MATCHUP COMBINATION FEATURES
    # --------------------------------------------------

    matchup_points_context_last10 = (
        mean_ignore_none(
            team_last10_points,
            opponent_last10_points_allowed
        )
    )


    matchup_pace_context_last10 = (
        mean_ignore_none(
            team_last10_pace,
            opponent_last10_pace
        )
    )


    # --------------------------------------------------
    # SAVE NEW VALUES INTO EXISTING V2 ROW
    # --------------------------------------------------

    new_values = {

        "last3_minutes":
            last3_minutes,

        "minutes_trend_3_vs_10":
            minutes_trend_3_vs_10,

        "team_games_before":
            len(
                prior_team_games
            ),

        "opponent_team_games_before":
            len(
                prior_opponent_games
            ),

        "team_last5_points":
            team_last5_points,

        "team_last10_points":
            team_last10_points,

        "opponent_last5_points_allowed":
            opponent_last5_points_allowed,

        "opponent_last10_points_allowed":
            opponent_last10_points_allowed,

        "team_last5_pace":
            team_last5_pace,

        "team_last10_pace":
            team_last10_pace,

        "opponent_last5_pace":
            opponent_last5_pace,

        "opponent_last10_pace":
            opponent_last10_pace,

        "team_rest_days":
            team_rest_days,

        "opponent_rest_days":
            opponent_rest_days,

        "team_back_to_back":
            team_back_to_back,

        "opponent_back_to_back":
            opponent_back_to_back,

        "matchup_points_context_last10":
            matchup_points_context_last10,

        "matchup_pace_context_last10":
            matchup_pace_context_last10,
    }


    for column, value in new_values.items():

        row[column] = clean_for_csv(
            value
        )

        if value is not None:

            coverage[
                column
            ] += 1


    if (
        row_number % 5000
        ==
        0
    ):

        print(
            f"Processed "
            f"{row_number}/"
            f"{len(rows)} rows"
        )


# --------------------------------------------------
# SAVE V3
# --------------------------------------------------

v3_fieldnames = (
    v2_fieldnames
    +
    NEW_COLUMNS
)


with open(
    OUTPUT_FILE,
    "w",
    newline="",
    encoding="utf-8"
) as csv_file:

    writer = csv.DictWriter(
        csv_file,
        fieldnames=v3_fieldnames
    )

    writer.writeheader()

    writer.writerows(
        rows
    )


# --------------------------------------------------
# AUDIT
# --------------------------------------------------

actual_v3_only_columns = [

    column

    for column in v3_fieldnames

    if column not in v2_fieldnames
]


print()
print("=" * 70)

print(
    "V3 DATASET COMPLETE ✅"
)

print(
    "Training rows:",
    len(rows)
)

print(
    "V2 columns:",
    len(v2_fieldnames)
)

print(
    "V3 columns:",
    len(v3_fieldnames)
)

print(
    "New V3 columns:",
    len(
        actual_v3_only_columns
    )
)


print()
print(
    "V3-ONLY COLUMN AUDIT"
)

print(
    "-" * 70
)


for column in actual_v3_only_columns:

    percent = (
        coverage[column]
        /
        len(rows)
        *
        100
    )

    print(
        f"{column}: "
        f"{coverage[column]}/"
        f"{len(rows)} "
        f"({percent:.2f}% populated)"
    )


if (
    len(actual_v3_only_columns)
    !=
    len(NEW_COLUMNS)
):

    print()
    print(
        "COLUMN AUDIT FAILED ❌"
    )

    raise RuntimeError(
        "Unexpected V3 column count."
    )


print()

print(
    "Same rows as V2:",
    len(rows),
    "✅"
)

print(
    "Saved as:",
    OUTPUT_FILE
)

print()

print(
    "NO-LEAKAGE RULE: "
    "all new context uses games "
    "strictly before the target date ✅"
)

print()

print(
    "V3 BUILD SUCCESSFUL ✅"
)