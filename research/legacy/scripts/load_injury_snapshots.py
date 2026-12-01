import os
import sqlite3
import requests

from datetime import datetime, timezone
from dotenv import load_dotenv


# ============================================================
# SETTINGS
# ============================================================

DB_NAME = "nba_trader.db"

INJURY_URL = (
    "https://api.balldontlie.io/v1/player_injuries"
)

PER_PAGE = 100


# ============================================================
# API KEY
# ============================================================

load_dotenv()

API_KEY = os.getenv(
    "BALLDONTLIE_API_KEY"
)


if not API_KEY:

    raise RuntimeError(
        "BALLDONTLIE_API_KEY not found in .env"
    )


HEADERS = {
    "Authorization": API_KEY
}


# ============================================================
# DATABASE
# ============================================================

connection = sqlite3.connect(
    DB_NAME
)

cursor = connection.cursor()


cursor.execute(
    """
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
    )
    """
)


cursor.execute(
    """
    CREATE INDEX IF NOT EXISTS
    idx_injury_snapshots_player

    ON injury_snapshots(
        player_id,
        captured_at
    )
    """
)


connection.commit()


# ============================================================
# DOWNLOAD ALL CURRENT INJURIES
# ============================================================

print()
print("DOWNLOADING NBA INJURY SNAPSHOT")
print("=" * 70)


snapshot_time = datetime.now(
    timezone.utc
).isoformat()


all_injuries = []

cursor_value = None


while True:

    params = {
        "per_page": PER_PAGE
    }


    if cursor_value is not None:

        params[
            "cursor"
        ] = cursor_value


    response = requests.get(
        INJURY_URL,
        headers=HEADERS,
        params=params,
        timeout=30
    )


    response.raise_for_status()


    payload = response.json()


    injuries = payload.get(
        "data",
        []
    )


    all_injuries.extend(
        injuries
    )


    print(
        "Downloaded:",
        len(all_injuries)
    )


    meta = payload.get(
        "meta",
        {}
    )


    cursor_value = meta.get(
        "next_cursor"
    )


    if cursor_value is None:

        break


# ============================================================
# SAVE SNAPSHOT
# ============================================================

saved = 0


for injury in all_injuries:

    player = injury.get(
        "player",
        {}
    )


    player_id = player.get(
        "id"
    )


    if player_id is None:

        continue


    cursor.execute(
        """
        INSERT INTO injury_snapshots (

            captured_at,
            player_id,
            team_id,

            first_name,
            last_name,

            status,
            return_date,
            description

        )

        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,

        (

            snapshot_time,

            player_id,

            player.get(
                "team_id"
            ),

            player.get(
                "first_name"
            ),

            player.get(
                "last_name"
            ),

            injury.get(
                "status"
            ),

            injury.get(
                "return_date"
            ),

            injury.get(
                "description"
            )
        )
    )


    saved += 1


connection.commit()


# ============================================================
# SUMMARY
# ============================================================

print()
print("=" * 70)

print(
    "INJURY SNAPSHOT SAVED ✅"
)

print(
    "Snapshot time:",
    snapshot_time
)

print(
    "Players listed with injuries:",
    saved
)


# ============================================================
# STATUS BREAKDOWN
# ============================================================

cursor.execute(
    """
    SELECT
        status,
        COUNT(*)

    FROM injury_snapshots

    WHERE captured_at = ?

    GROUP BY status

    ORDER BY COUNT(*) DESC
    """,
    (
        snapshot_time,
    )
)


print()
print(
    "STATUS BREAKDOWN"
)

print(
    "-" * 70
)


for status, count in cursor.fetchall():

    print(
        f"{status}: {count}"
    )


# ============================================================
# SAMPLE PLAYERS
# ============================================================

cursor.execute(
    """
    SELECT

        first_name,
        last_name,
        team_id,
        status,
        return_date

    FROM injury_snapshots

    WHERE captured_at = ?

    ORDER BY
        status,
        last_name

    LIMIT 20
    """,
    (
        snapshot_time,
    )
)


print()
print(
    "SAMPLE CURRENT INJURIES"
)

print(
    "-" * 70
)


for row in cursor.fetchall():

    print(
        row
    )


connection.close()


print()
print(
    "Saved into nba_trader.db"
)

print(
    "Table: injury_snapshots"
)

print()

print(
    "INJURY LOAD COMPLETE ✅"
)