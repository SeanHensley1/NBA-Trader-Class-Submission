import csv
import os
import sqlite3


# ============================================================
# SETTINGS
# ============================================================

DB_NAME = "nba_trader.db"

INPUT_FILE = (
    "training_dataset_v3.csv"
)

OUTPUT_FILE = (
    "training_minutes_v4.csv"
)


# ============================================================
# CHECK FILES
# ============================================================

if not os.path.exists(INPUT_FILE):

    raise FileNotFoundError(
        f"{INPUT_FILE} not found."
    )


if not os.path.exists(DB_NAME):

    raise FileNotFoundError(
        f"{DB_NAME} not found."
    )


# ============================================================
# LOAD V3 DATASET
# ============================================================

print()
print("BUILDING V4 EXPECTED-MINUTES DATASET")
print("=" * 70)


with open(
    INPUT_FILE,
    "r",
    newline="",
    encoding="utf-8"
) as csv_file:

    reader = csv.DictReader(
        csv_file
    )

    original_columns = list(
        reader.fieldnames
    )

    rows = list(
        reader
    )


print(
    "V3 rows:",
    len(rows)
)

print(
    "V3 columns:",
    len(original_columns)
)


# ============================================================
# LOAD ACTUAL HISTORICAL MINUTES
# ============================================================

connection = sqlite3.connect(
    DB_NAME
)

connection.row_factory = (
    sqlite3.Row
)

cursor = connection.cursor()


cursor.execute(
    """
    SELECT

        player_id,
        team_id,
        game_date,
        minutes

    FROM player_game_stats

    WHERE minutes > 0
    """
)


minute_lookup = {}


for game in cursor.fetchall():

    key = (

        int(
            game["player_id"]
        ),

        int(
            game["team_id"]
        ),

        str(
            game["game_date"]
        )[:10]
    )


    minute_lookup[
        key
    ] = float(
        game["minutes"]
    )


connection.close()


print(
    "Historical minute records:",
    len(minute_lookup)
)


# ============================================================
# MATCH V3 ROWS TO ACTUAL MINUTES
# ============================================================

output_rows = []

matched = 0

missing = 0


for row in rows:

    key = (

        int(
            float(
                row["player_id"]
            )
        ),

        int(
            float(
                row["team_id"]
            )
        ),

        str(
            row["game_date"]
        )[:10]
    )


    actual_minutes = (
        minute_lookup.get(
            key
        )
    )


    if actual_minutes is None:

        missing += 1

        continue


    new_row = dict(
        row
    )


    new_row[
        "target_minutes"
    ] = actual_minutes


    output_rows.append(
        new_row
    )


    matched += 1


# ============================================================
# SAVE
# ============================================================

if len(output_rows) == 0:

    raise RuntimeError(
        "No historical minutes were matched."
    )


output_columns = (
    original_columns
    +
    ["target_minutes"]
)


with open(
    OUTPUT_FILE,
    "w",
    newline="",
    encoding="utf-8"
) as csv_file:

    writer = csv.DictWriter(

        csv_file,

        fieldnames=output_columns
    )


    writer.writeheader()


    writer.writerows(
        output_rows
    )


# ============================================================
# AUDIT TARGET MINUTES
# ============================================================

minutes_values = [

    float(
        row["target_minutes"]
    )

    for row in output_rows
]


average_minutes = (

    sum(minutes_values)
    /
    len(minutes_values)
)


min_minutes = min(
    minutes_values
)


max_minutes = max(
    minutes_values
)


under_5 = sum(

    1

    for value in minutes_values

    if value < 5
)


over_40 = sum(

    1

    for value in minutes_values

    if value > 40
)


# ============================================================
# SUMMARY
# ============================================================

print()
print("=" * 70)

print(
    "V4 MINUTES DATASET COMPLETE ✅"
)


print(
    "Matched rows:",
    matched
)


print(
    "Missing rows:",
    missing
)


print(
    "Output rows:",
    len(output_rows)
)


print(
    "Output columns:",
    len(output_columns)
)


print()
print(
    "TARGET MINUTES AUDIT"
)

print(
    "-" * 70
)


print(
    "Average minutes:",
    round(
        average_minutes,
        2
    )
)


print(
    "Minimum minutes:",
    round(
        min_minutes,
        2
    )
)


print(
    "Maximum minutes:",
    round(
        max_minutes,
        2
    )
)


print(
    "Games under 5 minutes:",
    under_5
)


print(
    "Games over 40 minutes:",
    over_40
)


print()
print(
    "Saved as:",
    OUTPUT_FILE
)


print()
print(
    "V4 MINUTES DATASET READY ✅"
)