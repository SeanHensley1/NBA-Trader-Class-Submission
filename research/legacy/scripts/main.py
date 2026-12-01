import os
import requests

from dotenv import load_dotenv

from database import (
    initialize_database,
    save_player,
    save_game,
    print_database_summary
)


# -----------------------------------
# SETTINGS
# -----------------------------------

SEASONS = [
    2023,
    2024,
    2025
]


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
# PLAYER SEARCH
# -----------------------------------

def find_player(player_name):

    url = (
        "https://api.balldontlie.io/v1/players"
    )

    words = (
        player_name
        .strip()
        .split()
    )

    suffixes = {
        "jr",
        "jr.",
        "sr",
        "sr.",
        "ii",
        "iii",
        "iv"
    }

    if (
        len(words) > 1
        and words[-1].lower() in suffixes
    ):

        search_term = words[-2]

    else:

        search_term = words[-1]


    params = {
        "search": search_term,
        "per_page": 100
    }


    response = requests.get(
        url,
        headers=HEADERS,
        params=params,
        timeout=30
    )

    response.raise_for_status()


    players = (
        response
        .json()["data"]
    )


    target_name = (
        player_name
        .lower()
        .strip()
    )


    for player in players:

        full_name = (
            player["first_name"]
            + " "
            + player["last_name"]
        )

        if (
            full_name.lower()
            == target_name
        ):

            return player


    return None


# -----------------------------------
# DOWNLOAD PLAYER STATS
# -----------------------------------

def get_player_stats(player_id):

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


        response = requests.get(
            url,
            headers=HEADERS,
            params=params,
            timeout=30
        )

        response.raise_for_status()

        result = response.json()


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
                + int(pieces[1]) / 60
            )

        except ValueError:

            return 0


    try:

        return float(value)

    except ValueError:

        return 0


# -----------------------------------
# AVERAGE
# -----------------------------------

def average(
    games,
    stat_name
):

    if len(games) == 0:

        return 0


    values = [
        game.get(
            stat_name,
            0
        )

        for game in games
    ]


    return (
        sum(values)
        / len(values)
    )


# -----------------------------------
# PLAYER INPUT
# -----------------------------------

print()

player_name = input(
    "Enter an NBA player name: "
).strip()


player = find_player(
    player_name
)


if player is None:

    print()
    print(
        "❌ Player not found."
    )

    raise SystemExit


player_id = player["id"]


full_name = (
    player["first_name"]
    + " "
    + player["last_name"]
)


team_name = (
    player["team"]["full_name"]
)


print()
print("PLAYER FOUND ✅")
print("=" * 50)

print(
    "Name:",
    full_name
)

print(
    "Current Team:",
    team_name
)

print(
    "Player ID:",
    player_id
)


save_player(
    player
)


# -----------------------------------
# DOWNLOAD DATA
# -----------------------------------

print()

print(
    "Downloading seasons:",
    SEASONS
)


games = get_player_stats(
    player_id
)


games.sort(
    key=lambda game:
    game["game"]["date"],
    reverse=True
)


# -----------------------------------
# REMOVE DNPs
# -----------------------------------

played_games = [
    game

    for game in games

    if get_minutes(
        game["min"]
    ) > 0
]


if len(played_games) == 0:

    print()
    print(
        "❌ No played games found."
    )

    raise SystemExit


# -----------------------------------
# SAVE RICH GAME DATA
# -----------------------------------

for game in played_games:

    save_game(
        game,
        player_id
    )


print_database_summary()


# -----------------------------------
# RECENT WINDOWS
# -----------------------------------

last_5 = (
    played_games[:5]
)

last_10 = (
    played_games[:10]
)

last_20 = (
    played_games[:20]
)


# -----------------------------------
# FEATURE REPORT
# -----------------------------------

print()

print(
    full_name.upper(),
    "FEATURE REPORT"
)

print(
    "=" * 50
)


print(
    "Seasons downloaded:",
    SEASONS
)


print(
    "Total played games returned:",
    len(played_games)
)


# -----------------------------------
# LAST 5
# -----------------------------------

print()
print("LAST 5")

print(
    "-" * 50
)

print(
    "PPG:",
    round(
        average(
            last_5,
            "pts"
        ),
        2
    )
)

print(
    "RPG:",
    round(
        average(
            last_5,
            "reb"
        ),
        2
    )
)

print(
    "APG:",
    round(
        average(
            last_5,
            "ast"
        ),
        2
    )
)

print(
    "3PM:",
    round(
        average(
            last_5,
            "fg3m"
        ),
        2
    )
)

print(
    "FGA:",
    round(
        average(
            last_5,
            "fga"
        ),
        2
    )
)

print(
    "3PA:",
    round(
        average(
            last_5,
            "fg3a"
        ),
        2
    )
)

print(
    "FTA:",
    round(
        average(
            last_5,
            "fta"
        ),
        2
    )
)

print(
    "TOV:",
    round(
        average(
            last_5,
            "turnover"
        ),
        2
    )
)

print(
    "STL:",
    round(
        average(
            last_5,
            "stl"
        ),
        2
    )
)

print(
    "BLK:",
    round(
        average(
            last_5,
            "blk"
        ),
        2
    )
)


# -----------------------------------
# LAST 10
# -----------------------------------

print()
print("LAST 10")

print(
    "-" * 50
)

print(
    "PPG:",
    round(
        average(
            last_10,
            "pts"
        ),
        2
    )
)

print(
    "RPG:",
    round(
        average(
            last_10,
            "reb"
        ),
        2
    )
)

print(
    "APG:",
    round(
        average(
            last_10,
            "ast"
        ),
        2
    )
)

print(
    "3PM:",
    round(
        average(
            last_10,
            "fg3m"
        ),
        2
    )
)

print(
    "FGA:",
    round(
        average(
            last_10,
            "fga"
        ),
        2
    )
)

print(
    "3PA:",
    round(
        average(
            last_10,
            "fg3a"
        ),
        2
    )
)

print(
    "FTA:",
    round(
        average(
            last_10,
            "fta"
        ),
        2
    )
)

print(
    "TOV:",
    round(
        average(
            last_10,
            "turnover"
        ),
        2
    )
)


# -----------------------------------
# LAST 20
# -----------------------------------

print()
print("LAST 20")

print(
    "-" * 50
)

print(
    "PPG:",
    round(
        average(
            last_20,
            "pts"
        ),
        2
    )
)

print(
    "RPG:",
    round(
        average(
            last_20,
            "reb"
        ),
        2
    )
)

print(
    "APG:",
    round(
        average(
            last_20,
            "ast"
        ),
        2
    )
)

print(
    "FGA:",
    round(
        average(
            last_20,
            "fga"
        ),
        2
    )
)

print(
    "3PA:",
    round(
        average(
            last_20,
            "fg3a"
        ),
        2
    )
)


# -----------------------------------
# HOME / AWAY
# -----------------------------------

home_games = [
    game

    for game in last_20

    if (
        game["team"]["id"]
        ==
        game["game"]["home_team_id"]
    )
]


away_games = [
    game

    for game in last_20

    if (
        game["team"]["id"]
        ==
        game["game"]["visitor_team_id"]
    )
]


print()
print("HOME / AWAY")

print(
    "-" * 50
)

print(
    "Home games in last 20:",
    len(home_games)
)

print(
    "Away games in last 20:",
    len(away_games)
)

print(
    "Home PPG:",
    round(
        average(
            home_games,
            "pts"
        ),
        2
    )
)

print(
    "Away PPG:",
    round(
        average(
            away_games,
            "pts"
        ),
        2
    )
)


# -----------------------------------
# RECENT GAME LOG
# -----------------------------------

print()
print("RECENT GAME LOG")

print(
    "-" * 50
)


for game in last_10:

    team_id = (
        game["team"]["id"]
    )

    home_team_id = (
        game["game"]["home_team_id"]
    )

    visitor_team_id = (
        game["game"]["visitor_team_id"]
    )


    if team_id == home_team_id:

        location = "HOME"

        opponent_id = (
            visitor_team_id
        )

    else:

        location = "AWAY"

        opponent_id = (
            home_team_id
        )


    print(
        game["game"]["date"],
        "|",
        location,
        "| OPP ID:",
        opponent_id,
        "| MIN:",
        game["min"],
        "| PTS:",
        game["pts"],
        "| FGA:",
        game["fga"],
        "| 3PA:",
        game["fg3a"],
        "| FTA:",
        game["fta"]
    )