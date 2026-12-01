import os
import time
import requests

from dotenv import load_dotenv

from database import (
    initialize_database,
    save_player,
    save_games,
    print_database_summary,
    is_player_complete,
    mark_player_started,
    mark_player_complete,
    mark_player_error
)


# -----------------------------------
# SETTINGS
# -----------------------------------

SEASONS = [
    2023,
    2024,
    2025
]

# Loads this many NEW players each run.
# Rerun the script to continue.
BATCH_SIZE = 999

# Conservative delay while using
# the trial / low request limit.
REQUEST_DELAY_SECONDS = 0.2


SEASONS_KEY = ",".join(
    str(season)
    for season in SEASONS
)


# -----------------------------------
# API SETUP
# -----------------------------------

load_dotenv()

api_key = os.getenv(
    "BALLDONTLIE_API_KEY"
)


if not api_key:

    raise ValueError(
        "BALLDONTLIE_API_KEY was not found in .env"
    )


HEADERS = {
    "Authorization": api_key
}


initialize_database()


# -----------------------------------
# API REQUEST
# -----------------------------------

def api_get(
    url,
    params=None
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


            # Rate limited
            if response.status_code == 429:

                print(
                    "⚠️ Rate limit hit."
                )

                print(
                    "Waiting before retry..."
                )

                time.sleep(
                    REQUEST_DELAY_SECONDS
                    * 2
                )

                continue


            response.raise_for_status()

            result = response.json()


            # Keep requests safely spaced.
            time.sleep(
                REQUEST_DELAY_SECONDS
            )


            return result


        except requests.RequestException as error:

            print(
                "⚠️ Request failed:"
            )

            print(
                error
            )


            if attempts >= 5:

                raise


            print(
                "Retrying..."
            )

            time.sleep(
                REQUEST_DELAY_SECONDS
            )


    raise RuntimeError(
        "API request failed after retries."
    )


# -----------------------------------
# GET ACTIVE PLAYERS
# -----------------------------------

def get_active_players():

    url = (
        "https://api.balldontlie.io/v1/players/active"
    )

    players = []

    cursor = None


    while True:

        params = {
            "per_page": 100
        }


        if cursor is not None:

            params["cursor"] = cursor


        result = api_get(
            url,
            params
        )


        players.extend(
            result["data"]
        )


        cursor = (
            result
            .get("meta", {})
            .get("next_cursor")
        )


        if cursor is None:

            break


    return players


# -----------------------------------
# GET PLAYER HISTORY
# -----------------------------------

def get_player_stats(
    player_id
):

    url = (
        "https://api.balldontlie.io/v1/stats"
    )

    all_games = []

    cursor = None


    while True:

        params = [
            (
                "player_ids[]",
                player_id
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
            url,
            params
        )


        all_games.extend(
            result["data"]
        )


        cursor = (
            result
            .get("meta", {})
            .get("next_cursor")
        )


        if cursor is None:

            break


    return all_games


# -----------------------------------
# MINUTES
# -----------------------------------

def get_minutes(value):

    if value is None:

        return 0


    value = str(value)


    if ":" in value:

        pieces = value.split(":")

        try:

            return (
                int(pieces[0])
                +
                int(pieces[1]) / 60
            )

        except ValueError:

            return 0


    try:

        return float(value)

    except ValueError:

        return 0


# -----------------------------------
# START
# -----------------------------------

print()
print(
    "NBA RESUMABLE BULK LOADER"
)

print(
    "=" * 60
)

print(
    "Seasons:",
    SEASONS
)

print(
    "Batch size:",
    BATCH_SIZE
)

print()
print(
    "Downloading active-player list..."
)


active_players = (
    get_active_players()
)


print()
print(
    "Active players found:",
    len(active_players)
)


# -----------------------------------
# FIND PLAYERS NOT YET COMPLETED
# -----------------------------------

remaining_players = []


for player in active_players:

    player_id = player["id"]


    if not is_player_complete(
        player_id,
        SEASONS_KEY
    ):

        remaining_players.append(
            player
        )


print(
    "Players still needing history:",
    len(remaining_players)
)


players_to_load = (
    remaining_players[
        :BATCH_SIZE
    ]
)


if len(players_to_load) == 0:

    print()
    print(
        "EVERY ACTIVE PLAYER IS COMPLETE ✅"
    )

    print_database_summary()

    raise SystemExit


print()
print(
    "Loading this batch:",
    len(players_to_load)
)

print(
    "=" * 60
)


# -----------------------------------
# LOAD PLAYERS
# -----------------------------------

for number, player in enumerate(
    players_to_load,
    start=1
):

    player_id = player["id"]


    full_name = (
        player["first_name"]
        +
        " "
        +
        player["last_name"]
    )


    print()
    print(
        f"[{number}/{len(players_to_load)}]"
    )

    print(
        "PLAYER:",
        full_name
    )


    # -----------------------------------
    # MARK STARTED
    # -----------------------------------

    mark_player_started(
        player_id,
        full_name,
        SEASONS_KEY
    )


    try:

        # Save current player info.
        save_player(
            player
        )


        # Download history.
        games = get_player_stats(
            player_id
        )


        # Filter DNP rows.
        played_games = [
            game

            for game in games

            if get_minutes(
                game.get("min")
            ) > 0
        ]


        print(
            "Played games found:",
            len(played_games)
        )


        # Save all games in one DB transaction.
        processed = save_games(
            played_games,
            player_id
        )


        print(
            "Rows processed:",
            processed
        )


        # Mark this player finished.
        mark_player_complete(
            player_id,
            full_name,
            SEASONS_KEY,
            processed
        )


        print(
            "STATUS: COMPLETE ✅"
        )


    except KeyboardInterrupt:

        print()
        print(
            "Loader stopped manually."
        )

        print(
            "Progress already saved."
        )

        raise


    except Exception as error:

        mark_player_error(
            player_id,
            full_name,
            SEASONS_KEY,
            error
        )


        print(
            "STATUS: ERROR ❌"
        )

        print(
            error
        )

        print(
            "Moving to next player..."
        )


# -----------------------------------
# BATCH COMPLETE
# -----------------------------------

print()
print(
    "=" * 60
)

print(
    "BATCH COMPLETE ✅"
)

print_database_summary()

print()

print(
    "Run:"
)

print(
    "python bulk_load.py"
)

print(
    "again to continue with the next batch."
)