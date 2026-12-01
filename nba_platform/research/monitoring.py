"""Append-only settlement sidecar. Production prediction snapshots are read-only."""
import hashlib
import json
from datetime import datetime
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from nba_platform.config import utc_now
from nba_platform.prop_features import COMBOS
from nba_platform.prop_models import probability_metrics

SCHEMA='''CREATE TABLE IF NOT EXISTS settlements (
 settlement_id TEXT PRIMARY KEY, prediction_id TEXT NOT NULL, settled_at TEXT NOT NULL,
 source_hash TEXT NOT NULL, actual REAL NOT NULL, error REAL,
 outcome TEXT NOT NULL, recommendation_correct INTEGER, probability_json TEXT NOT NULL,
 UNIQUE(prediction_id,source_hash));'''


def outcome(actual,line):return 'OVER' if actual>line else 'UNDER' if actual<line else 'PUSH'


def settle(database, sidecar):
    source=sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True);source.row_factory=sqlite3.Row
    Path(sidecar).parent.mkdir(parents=True,exist_ok=True)
    added=0;skipped={}
    with sqlite3.connect(sidecar) as dest:
        dest.executescript(SCHEMA)
        for r in source.execute('SELECT * FROM prop_predictions'):
            def skip(reason):skipped[reason]=skipped.get(reason,0)+1
            if r['recommendation']=='INVALID' or r['projection'] is None:skip('INVALID_OR_NO_PROJECTION');continue
            game=source.execute('SELECT * FROM schedule_games WHERE game_id=?',(r['game_id'],)).fetchone()
            if not game or game['status_state']!='final':skip('GAME_NOT_VERIFIED_FINAL');continue
            if not game['tipoff_at'] or datetime.fromisoformat(r['created_at'].replace('Z','+00:00'))>=datetime.fromisoformat(game['tipoff_at'].replace('Z','+00:00')):
                skip('NOT_PROSPECTIVE_PREGAME');continue
            actual=source.execute('SELECT * FROM player_game_stats WHERE player_id=? AND game_id=?',(r['player_id'],r['game_id'])).fetchone()
            if not actual or actual['minutes'] is None or actual['minutes']<=0:skip('PARTICIPATION_UNRESOLVED');continue
            parts=COMBOS.get(r['prop_type'],[r['prop_type']])
            if any(t not in actual.keys() or actual[t] is None for t in parts):skip('MISSING_OUTCOME');continue
            value=float(sum(actual[t] for t in parts));result=outcome(value,r['user_line'])
            data_hash=hashlib.sha256(json.dumps(dict(actual),sort_keys=True).encode()).hexdigest()
            sid=hashlib.sha256((r['prediction_id']+data_hash).encode()).hexdigest()
            correct=int(result==r['recommendation']) if r['recommendation'] in ['OVER','UNDER'] else None
            probs={k:dict(probability=r[k.lower()+'_probability'],observed=int(result==k)) for k in ['OVER','UNDER','PUSH']}
            cur=dest.execute('INSERT OR IGNORE INTO settlements VALUES(?,?,?,?,?,?,?,?,?)',
                (sid,r['prediction_id'],utc_now(),data_hash,value,value-r['projection'],result,correct,json.dumps(probs)))
            added+=cur.rowcount
    source.close()
    return dict(added=added,skipped=skipped,production_predictions_modified=False)


def monitoring_report(database, sidecar):
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True) as c:
        frame=pd.read_sql_query('SELECT * FROM prop_predictions',c)
    with sqlite3.connect(Path(sidecar).resolve().as_uri()+'?mode=ro',uri=True) as c:
        settled=pd.read_sql_query('SELECT * FROM settlements ORDER BY settled_at,settlement_id',c).drop_duplicates('prediction_id',keep='last')
    frame=frame.merge(settled,on='prediction_id',how='inner',suffixes=('','_settled'))
    if frame.empty:return dict(settled_predictions=0,reason='No eligible completed prospective predictions yet',groups=[])
    dates=pd.to_datetime(frame.game_date)
    frame['season']=np.where(dates.dt.month>=7,dates.dt.year,dates.dt.year-1)
    current_season=int(frame.season.max())
    frame['role']=frame.expected_minutes.map(lambda x:'unknown' if pd.isna(x) else '30+' if x>=30 else '18-30' if x>=18 else '<18')
    frame['minutes_bucket']=frame['role']
    def context(row,key):return json.loads(row.context_json).get(key)
    frame['pace_bucket']=frame.apply(lambda r:'unknown' if context(r,'pace') is None else '100+' if context(r,'pace')>=100 else '<100',axis=1)
    frame['blowout_bucket']=frame.apply(lambda r:'unknown' if context(r,'blowout_probability') is None else '>=0.25' if context(r,'blowout_probability')>=.25 else '<0.25',axis=1)
    frame['matchup_availability']=frame.apply(lambda r:context(r,'primary_defender') or 'Unknown',axis=1)
    frame['confidence']=frame.confidence_json.map(lambda s:json.loads(s).get('method','unknown'))
    rows=[]
    dimensions=['season','prop_type','role','team_name','opponent_name','is_home','pace_bucket','minutes_bucket','confidence','recommendation','matchup_availability','blowout_bucket','model_version','valid']
    for dim in dimensions:
        for value,g in frame.groupby(dim,dropna=False):
            row=dict(dimension=dim,value=str(value),rows=len(g),unique_player_games=int(g[['player_id','game_id']].drop_duplicates().shape[0]),
                     mae=float(g.error.abs().mean()),rmse=float(np.sqrt((g.error**2).mean())))
            row['sample_status']='LOW_SAMPLE' if row['unique_player_games']<50 else 'DESCRIPTIVE'
            for side in ['over','under','push']:
                ix=g[side+'_probability'].notna()
                if ix.any():row[side]=probability_metrics((g.loc[ix,'outcome']==side.upper()).astype(int),g.loc[ix,side+'_probability'])
            rows.append(row)
    current=frame[frame.season==current_season]
    current_groups=[]
    for dim in dimensions:
        for value,g in current.groupby(dim,dropna=False):
            item=dict(dimension=dim,value=str(value),rows=len(g),mae=float(g.error.abs().mean()))
            item['unique_player_games']=int(g[['player_id','game_id']].drop_duplicates().shape[0])
            item['sample_status']='LOW_SAMPLE' if item['unique_player_games']<50 else 'DESCRIPTIVE'
            for side in ['over','under','push']:
                ix=g[side+'_probability'].notna()
                if ix.any():item[side]=probability_metrics((g.loc[ix,'outcome']==side.upper()).astype(int),g.loc[ix,side+'_probability'])
            current_groups.append(item)
    return dict(settled_predictions=len(frame),groups=rows,current_season=current_season,current_season_groups=current_groups,
                note='All persisted forecast versions retained; correlated repeated queries are not independent evidence. valid is reported separately. PASS is not a placed bet.')
