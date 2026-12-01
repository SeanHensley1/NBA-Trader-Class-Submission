"""Create a new local database with the published model registry."""

import argparse
from datetime import date, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from .config import ROOT, load_config, resolve_prop_artifact, today, utc_now
from .data import save_schedule
from .storage import connect, freshness, initialize

FIXTURE_PLAYERS = ((910001, 'Demo', 'Guard', 10, 'Demo Blue'),
                   (910002, 'Demo', 'Forward', 14, 'Demo Gold'),
                   (910003, 'Demo', 'Center', 10, 'Demo Blue'))
HISTORY_START = date(2025, 1, 1)
PARITY_DAY = HISTORY_START + timedelta(days=30)
REGISTRY_FIELDS = {
    'model_registry': ('model_version', 'model_name', 'model_path', 'artifact_sha256', 'registered_at',
                       'artifact_modified_at', 'feature_version', 'feature_schema_json', 'validation_mae',
                       'validation_notes', 'active'),
    'prop_model_registry': ('model_version', 'target', 'status', 'created_at', 'train_start', 'train_end',
                            'validation_start', 'validation_end', 'feature_schema_json', 'metrics_json',
                            'artifact_path', 'artifact_sha256', 'active'),
}


def install_registry(config):
    manifest = json.loads((ROOT / 'models/registry.json').read_text())
    verified = {}
    with connect(config['database']) as db:
        for table, fields in REGISTRY_FIELDS.items():
            for row in manifest[table]:
                artifact = (Path(config['model_path']) if table == 'model_registry'
                            else resolve_prop_artifact(config, row))
                if artifact not in verified:
                    verified[artifact] = sha256(artifact.read_bytes()).hexdigest()
                if verified[artifact] != row['artifact_sha256']:
                    raise ValueError(f"Artifact fingerprint mismatch for {row['model_version']}")
                db.execute(f"INSERT INTO {table} ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})",
                           tuple(row[field] for field in fields))


def seed_demo(config):
    """Insert deterministic fictional box scores and one upcoming fictional game."""
    now = utc_now()
    with connect(config['database']) as db:
        db.executemany('INSERT INTO players VALUES (?,?,?,?,?)', FIXTURE_PLAYERS)
        for i in range(38):
            day = (HISTORY_START + timedelta(days=i)).isoformat()
            for offset, (player, first, last, team, team_name) in enumerate(FIXTURE_PLAYERS):
                opponent = 14 if team == 10 else 10
                home = (team == 10) == (i % 2 == 0)
                makes = 6 + (i + offset) % 4
                threes = 1 + (i + offset) % 3
                points = 2 * makes + threes + 3
                db.execute('''INSERT INTO player_game_stats
                    (player_id,game_id,season,game_date,minutes,points,rebounds,assists,threes,
                     team_id,opponent_team_id,is_home,home_team_score,visitor_team_score,postseason,
                     fgm,fga,fg_pct,fg3a,fg3_pct,ftm,fta,ft_pct,oreb,dreb,steals,blocks,turnovers,
                     personal_fouls,plus_minus)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (player, 920000+i, 2025, day, 26+(i+offset)%9, points, 7, 4, threes, team,
                     opponent, int(home), 105+i%8, 101+i%6, 0, makes, 16, makes/16, 5,
                     threes/5, 3, 4, .75, 2, 5, 1, 0, 2, 2, 4))
                db.execute('''INSERT INTO player_advanced_stats
                    (player_id,game_id,season,game_date,period,pace,possessions,usage_percentage,
                     estimated_usage_percentage,offensive_rating,defensive_rating,net_rating,estimated_pace,
                     true_shooting_percentage,effective_field_goal_percentage,assist_percentage,
                     rebound_percentage,touches,passes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (player, 920000+i, 2025, day, 0, 97+i%6, 62+i%5, .24, .25, 111, 108, 3, 99,
                     .56, .53, .21, .14, 51+i%3, 33+i%4))
        for player, first, last, team, name in FIXTURE_PLAYERS:
            db.execute('INSERT INTO roster_snapshots VALUES (?,?,?,?,?)',
                       (now, player, f'{first} {last}', team, name))
        date_string = str(today(config) + timedelta(days=2))
        save_schedule(db, [dict(id=929999, date=date_string, datetime=date_string+'T23:59:00+00:00',
                                season=2026, status='Scheduled', status_state='scheduled', postseason=False,
                                home_team={'id': 10, 'full_name': 'Demo Blue'},
                                visitor_team={'id': 14, 'full_name': 'Demo Gold'})], now)
        db.execute('INSERT INTO injury_batches VALUES (?,0)', (now,))
        for source in ('games', 'advanced', 'injuries', 'schedule', 'rosters', 'lineups'):
            freshness(db, source, True, {'fixture': 'synthetic'}, timestamp=now)


def create_database(config, demo=False):
    destination = Path(config['database']).resolve()
    if destination.exists():
        raise FileExistsError('Destination already exists. Choose a new database path.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Publish only a complete database, and never overwrite an existing file.
    with tempfile.TemporaryDirectory(dir=destination.parent) as name:
        temporary = Path(name) / 'bootstrap.sqlite'
        sqlite3.connect(temporary).close()
        staging = dict(config, database=str(temporary))
        initialize(staging)
        install_registry(staging)
        if demo:
            seed_demo(staging)
        os.link(temporary, destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config')
    parser.add_argument('--database')
    parser.add_argument('--demo', action='store_true')
    args = parser.parse_args()
    config = load_config(args.config)
    if args.database:
        config['database'] = args.database
    try:
        create_database(config, demo=args.demo)
    except (OSError, ValueError, sqlite3.Error):
        parser.exit(1, 'Could not create the database. Check the path, existing file, and model hashes.\n')
    print('Synthetic demo database created.' if args.demo else 'Local database and model registry created.')


if __name__ == '__main__':
    main()
