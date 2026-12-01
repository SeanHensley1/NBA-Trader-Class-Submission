import argparse
import json
from uuid import uuid4
from .api import NBAClient
from .config import load_config, utc_now
from .storage import connect, initialize, event, freshness, json_text
from .data import update_data, discover_games, discover_rosters
from .predictions import predict_games
from .collection import refresh_lineups, refresh_supplemental
from .quality import inspect_quality


def run(config, action='daily', client=None):
    initialize(config)
    run_id = str(uuid4())
    with connect(config['database']) as conn:
        conn.execute('INSERT INTO pipeline_runs(run_id,started_at,status) VALUES(?,?,?)',(run_id,utc_now(),'RUNNING'))
    summary = {}; status = 'SUCCESS'
    try:
        client = client or NBAClient(config)
        if action in ('daily','update','predict'):
            summary['update'] = update_data(config,client,run_id)
            if summary['update']['errors']: status='DEGRADED'
            summary['supplemental'] = refresh_supplemental(config, client)
            quality = inspect_quality(config)
            summary['quality'] = quality
            if quality['blocking']: raise RuntimeError('Data quality checks failed; inspect data_quality_report.py')
        if action != 'update':
            try:
                games = discover_games(config,client)
            except Exception as exc:
                with connect(config['database']) as conn: freshness(conn,'schedule',False,error=str(exc))
                raise
            summary['upcoming_games'] = len(games)
            if not games:
                print('No eligible scheduled games found within the configured horizon.')
            elif action == 'schedule':
                for g in games: print(g['date'],g.get('datetime'),g['visitor_team']['full_name'],'vs',g['home_team']['full_name'])
            else:
                try:
                    roster = discover_rosters(config,client,games)
                except Exception as exc:
                    with connect(config['database']) as conn: freshness(conn,'rosters',False,error=str(exc))
                    raise
                summary['lineups'] = refresh_lineups(config,client,games)
                summary['predictions'] = predict_games(config,games,roster,run_id)
                if summary['predictions']['failed']: status='DEGRADED'
        with connect(config['database']) as conn:
            event(conn,'strategy','NO_STRATEGY_CONFIGURED' if not config['strategy']['enabled'] else
                  'Strategy configured; market/probability integration not active',run_id=run_id)
    except Exception as exc:
        status='FAILED'; summary['error']=str(exc)
        with connect(config['database']) as conn: event(conn,'pipeline',str(exc),'ERROR',run_id)
    finally:
        with connect(config['database']) as conn:
            conn.execute('UPDATE pipeline_runs SET finished_at=?,status=?,summary_json=? WHERE run_id=?',
                         (utc_now(),status,json_text(summary),run_id))
    print(f'\nPipeline: {status} | PAPER ONLY | {run_id}')
    return status,summary


def main(action='daily'):
    parser=argparse.ArgumentParser(description='NBA prediction platform — PAPER only')
    parser.add_argument('--config',help='Path to a non-secret JSON configuration file')
    args=parser.parse_args()
    status,_=run(load_config(args.config),action)
    raise SystemExit(0 if status=='SUCCESS' else 1)
