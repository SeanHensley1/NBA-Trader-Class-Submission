"""Bounded, restartable optional-data research backfill. Never writes production SQLite."""
import argparse
import json
from pathlib import Path
from nba_platform.api import NBAClient
from nba_platform.config import load_config, utc_now


def fetch(client, directory, family, endpoint, params):
    path = directory / (family + '.json')
    if path.exists():
        return json.loads(path.read_text())
    try:
        rows = client.all(endpoint, params)
        result = dict(family=family, endpoint=endpoint, params=params, captured_at=utc_now(),
                      status='AVAILABLE' if rows else 'EMPTY', rows=rows)
    except Exception as exc:
        result = dict(family=family, endpoint=endpoint, params=params, captured_at=utc_now(),
                      status='ERROR', error=str(exc), rows=[])
    path.write_text(json.dumps(result))
    print(family, result['status'], len(result['rows']), flush=True)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start', default='2026-10-20'); p.add_argument('--end', default='2026-11-11')
    p.add_argument('--output', default='data/research/v1_1_backfill')
    args = p.parse_args()
    from datetime import date
    days = (date.fromisoformat(args.end)-date.fromisoformat(args.start)).days
    if not 0 <= days <= 31: raise ValueError('Explicit backfill limited to 32 calendar dates per invocation')
    directory = Path(args.output); directory.mkdir(parents=True, exist_ok=True)
    client = NBAClient(load_config())
    params = dict(start_date=args.start, end_date=args.end)
    for family in ['passing', 'drives', 'possessions']:
        fetch(client, directory, family, '/nba/v1/stats/tracking', dict(params, type=family))
    fetch(client, directory, 'matchups', '/nba/v1/matchups', params)
    fetch(client, directory, 'plays_probe', '/nba/v1/plays', {'game_id':21718066})
    fetch(client, directory, 'lineups_probe', '/nba/v1/lineups', {'game_ids':[21718066]})
    fetch(client, directory, 'lineup_stats', '/nba/v1/lineup_stats', params)


if __name__ == '__main__': main()
