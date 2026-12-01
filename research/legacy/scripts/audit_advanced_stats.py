import os
import sqlite3


DB_NAME = "nba_trader.db"


# -----------------------------------
# CHECK DATABASE
# -----------------------------------

if not os.path.exists(DB_NAME):
    raise FileNotFoundError(
        f"{DB_NAME} was not found."
    )


connection = sqlite3.connect(DB_NAME)

cursor = connection.cursor()


# -----------------------------------
# ADVANCED COLUMNS TO CHECK
# -----------------------------------

columns = [
    "pace",
    "pace_per_40",
    "possessions",

    "usage_percentage",
    "estimated_usage_percentage",

    "offensive_rating",
    "defensive_rating",
    "net_rating",

    "estimated_offensive_rating",
    "estimated_defensive_rating",
    "estimated_net_rating",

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

    "speed",
    "distance",

    "contested_shots",
    "deflections",

    "fouls_drawn",

    "points_paint",
    "points_fast_break"
]


# -----------------------------------
# TOTAL ADVANCED ROWS
# -----------------------------------

cursor.execute(
    """
    SELECT COUNT(*)
    FROM player_advanced_stats
    """
)

total_rows = cursor.fetchone()[0]


print()
print("ADVANCED STATS AUDIT")
print("=" * 65)

print(
    "Total advanced player-game rows:",
    total_rows
)


if total_rows == 0:

    print()
    print(
        "❌ No advanced rows were found."
    )

    connection.close()

    raise SystemExit


# -----------------------------------
# COLUMN COVERAGE
# -----------------------------------

print()
print("COLUMN COVERAGE")
print("=" * 65)


results = []


for column in columns:

    cursor.execute(
        f"""
        SELECT COUNT(*)
        FROM player_advanced_stats
        WHERE {column} IS NOT NULL
        """
    )

    populated = cursor.fetchone()[0]


    percentage = (
        populated
        / total_rows
        * 100
    )


    results.append(
        (
            column,
            populated,
            percentage
        )
    )


# Sort highest coverage first
results.sort(
    key=lambda item: item[2],
    reverse=True
)


for (
    column,
    populated,
    percentage
) in results:

    if percentage >= 90:

        status = "✅"

    elif percentage >= 60:

        status = "⚠️"

    else:

        status = "❌"


    print(
        f"{column:<38}",
        f"{percentage:>6.2f}%",
        f"({populated}/{total_rows})",
        status
    )


# -----------------------------------
# PLAYER COVERAGE
# -----------------------------------

cursor.execute(
    """
    SELECT COUNT(DISTINCT player_id)
    FROM player_advanced_stats
    """
)

advanced_players = (
    cursor.fetchone()[0]
)


cursor.execute(
    """
    SELECT COUNT(*)
    FROM players
    """
)

database_players = (
    cursor.fetchone()[0]
)


print()
print("PLAYER COVERAGE")
print("=" * 65)


print(
    "Players in main database:",
    database_players
)

print(
    "Players with advanced stats:",
    advanced_players
)


if database_players > 0:

    player_percentage = (
        advanced_players
        / database_players
        * 100
    )

    print(
        "Player coverage:",
        round(
            player_percentage,
            2
        ),
        "%"
    )


# -----------------------------------
# MATCH ADVANCED ROWS TO NORMAL GAMES
# -----------------------------------

cursor.execute(
    """
    SELECT COUNT(*)

    FROM player_game_stats g

    INNER JOIN player_advanced_stats a

        ON
            g.player_id = a.player_id

        AND
            g.game_id = a.game_id

        AND
            a.period = 0

    WHERE g.minutes > 0
    """
)

matched_rows = (
    cursor.fetchone()[0]
)


cursor.execute(
    """
    SELECT COUNT(*)

    FROM player_game_stats

    WHERE minutes > 0
    """
)

normal_game_rows = (
    cursor.fetchone()[0]
)


print()
print("GAME MATCH COVERAGE")
print("=" * 65)


print(
    "Normal played-game rows:",
    normal_game_rows
)

print(
    "Rows matched to advanced stats:",
    matched_rows
)


if normal_game_rows > 0:

    match_percentage = (
        matched_rows
        / normal_game_rows
        * 100
    )

    print(
        "Match coverage:",
        round(
            match_percentage,
            2
        ),
        "%"
    )


# -----------------------------------
# SAMPLE VALUES
# -----------------------------------

print()
print("SAMPLE ADVANCED ROW")
print("=" * 65)


cursor.execute(
    """
    SELECT

        player_id,
        game_id,
        game_date,

        pace,
        possessions,
        usage_percentage,

        offensive_rating,
        defensive_rating,
        net_rating,

        true_shooting_percentage,
        touches,
        passes

    FROM player_advanced_stats

    WHERE usage_percentage IS NOT NULL

    LIMIT 1
    """
)


sample = (
    cursor.fetchone()
)


if sample is None:

    print(
        "No populated sample row found."
    )

else:

    labels = [
        "Player ID",
        "Game ID",
        "Game Date",
        "Pace",
        "Possessions",
        "Usage %",
        "Offensive Rating",
        "Defensive Rating",
        "Net Rating",
        "True Shooting %",
        "Touches",
        "Passes"
    ]


    for label, value in zip(
        labels,
        sample
    ):

        print(
            f"{label}:",
            value
        )


connection.close()


print()
print("AUDIT COMPLETE ✅")