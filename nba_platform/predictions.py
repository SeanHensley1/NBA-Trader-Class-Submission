import json
import math
from datetime import datetime, timezone
from uuid import uuid4
import pandas as pd
from .config import utc_now, ROOT
from .storage import connect, digest, event, json_text, store_prediction
from .data import pregame
from .features import FeatureBuilder, load_model


def freshness_issues(config, rows, sources=('games','injuries','schedule','rosters')):
    now = datetime.now(timezone.utc)
    by_source = {r['source']:r for r in rows}
    issues = []
    for source in sources:
        r = by_source.get(source)
        if not r or not r['last_success'] or r['status'] != 'OK':
            issues.append(f'{source}: missing or failed refresh'); continue
        age = (now-datetime.fromisoformat(r['last_success'])).total_seconds()/3600
        if age < 0 or age > config['stale_hours'][source]:
            issues.append(f'{source}: stale timestamp')
    return issues


def predict_games(config, games, roster, run_id):
    model, fingerprint = load_model(config)
    builder = FeatureBuilder(config,model)
    with connect(config['database'],readonly=True) as conn:
        source_rows = [dict(r) for r in conn.execute('SELECT * FROM data_freshness')]
        batch = conn.execute('SELECT captured_at FROM injury_batches ORDER BY captured_at DESC LIMIT 1').fetchone()
        injury_stamp = batch[0] if batch else None
        injuries = {r['player_id']:dict(r) for r in conn.execute(
            'SELECT * FROM injury_snapshots WHERE captured_at=?',(injury_stamp,))}
    issues = freshness_issues(config,source_rows)
    if issues:
        raise RuntimeError('Required data is not ready: '+ '; '.join(issues))
    advanced = freshness_issues(config,source_rows,('advanced',))
    if advanced:
        with connect(config['database']) as conn:
            event(conn,'stale_data','; '.join(advanced)+'; V3 uses available history and its trained imputer','WARNING',run_id)
    sources = {r['source']:r['last_success'] for r in source_rows}
    data_as_of = min(sources[s] for s in ('games','injuries','schedule','rosters'))
    summary = dict(predicted=0,skipped=0,failed=0,new_records=0)
    exports = []
    for game in games:
        print(f"\n{game['visitor_team']['full_name']} vs {game['home_team']['full_name']} — {game['date'][:10]}")
        for team in (game['visitor_team'],game['home_team']):
            print(f"\n{team['full_name']}")
            for player in [p for p in roster if p['team_id']==team['id']]:
                stamp = utc_now()
                injury = injuries.get(player['player_id'],{})
                injury_status = injury.get('status') or 'Not listed'
                opponent = game['visitor_team'] if team['id']==game['home_team']['id'] else game['home_team']
                row = dict(prediction_id=str(uuid4()),run_id=run_id,generated_at=stamp,
                           game_id=game['id'],game_date=game['date'][:10],**player,
                           opponent_team_id=opponent['id'],opponent_team_name=opponent['full_name'],
                           is_home=int(team['id']==game['home_team']['id']),prediction_stage='PREGAME',
                           model_name='V3 Gradient Boosting points',model_version=config['model_version'],
                           injury_status=injury_status,injury_captured_at=injury_stamp,data_as_of=data_as_of,
                           freshness_json=json_text(sources),feature_version=config['feature_version'],
                           probability=None,probabilities_json=None,status='SUCCESS',skip_reason=None,
                           projected_points=None,features_json=None)
                features = None
                try:
                    if not pregame(game):
                        raise ValueError('Game started or tipoff/status cannot be verified')
                    if injury_status.strip().lower() == 'out':
                        raise ValueError('Player ruled Out')
                    frame = builder.build(player,game)
                    features = json.loads(frame.to_json(orient='records'))[0]
                    row['features_json'] = json_text(features)
                    projected = float(model.predict(frame)[0])
                    if not math.isfinite(projected):
                        raise RuntimeError('Non-finite model prediction')
                    # Check again after feature computation so a game crossing tipoff is not labeled pregame.
                    if not pregame(game):
                        raise ValueError('Tipoff passed during prediction')
                    row['projected_points'] = projected
                    summary['predicted'] += 1
                    print(f"  {player['player_name']:<30} {projected:5.1f}  {injury_status}")
                except (ValueError,RuntimeError) as exc:
                    row['status']='SKIPPED'; row['skip_reason']=str(exc); summary['skipped']+=1
                except Exception as exc:
                    row['status']='FAILED'; row['skip_reason']=f'{type(exc).__name__}: {exc}'; summary['failed']+=1
                # Identity is stable across repeated refresh timestamps, but changes with actual inputs.
                row['input_hash'] = digest(dict(features=features,injury=injury_status,model=fingerprint,
                    team=team['id'],opponent=opponent['id'],date=game['date'][:10],tipoff=game.get('datetime'),
                    status=row['status'],reason=row['skip_reason']))
                with connect(config['database']) as conn:
                    before = conn.total_changes
                    prediction_id = store_prediction(conn,row)
                    summary['new_records'] += conn.total_changes-before
                    if row['status'] != 'SUCCESS':
                        event(conn,'skipped_player' if row['status']=='SKIPPED' else 'prediction_failure',
                              f"{player['player_name']}: {row['skip_reason']}",
                              'INFO' if row['status']=='SKIPPED' else 'ERROR',run_id,game['id'],player['player_id'])
                if row['status']=='SUCCESS':
                    exports.append(dict(prediction_id=prediction_id,game_date=row['game_date'],game_id=game['id'],
                         player=player['player_name'],team=team['full_name'],opponent=opponent['full_name'],
                         projected_points=row['projected_points'],injury_status=injury_status,model_version=config['model_version']))
    if config['export_csv']:
        pd.DataFrame(exports,columns=['prediction_id','game_date','game_id','player','team','opponent',
                     'projected_points','injury_status','model_version']).to_csv(ROOT/'pregame_predictions.csv',index=False)
    print('\nPREDICTIONS COMPLETE',summary)
    return summary
