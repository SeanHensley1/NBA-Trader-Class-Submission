"""Shared strictly-prior-date feature engine for all supported prop targets."""
import numpy as np
import pandas as pd
from .storage import connect
from .quality import invalid_rows

CORE=['points','rebounds','assists','threes','turnovers','fgm','fga']
SUPPORT=['minutes','fg3a','fta','ftm']
COMBOS={'pra':['points','rebounds','assists'],'pr':['points','rebounds'],'pa':['points','assists'],'ra':['rebounds','assists']}
ADVANCED=['pace','possessions','usage_percentage','touches','passes','true_shooting_percentage']
BASIC=CORE+SUPPORT


def load_history(config):
    database = config.get('historical_database', config['database'])
    with connect(database,readonly=True) as c:
        frame=pd.read_sql_query('SELECT g.*,'+','.join('a.'+a for a in ADVANCED)+''' FROM player_game_stats g
            LEFT JOIN player_advanced_stats a ON g.player_id=a.player_id AND g.game_id=a.game_id AND a.period=0''',c)
    frame['game_date']=pd.to_datetime(frame.game_date).dt.normalize()
    if frame.duplicated(['player_id','game_id']).any() or invalid_rows(frame).any():
        raise ValueError('Historical data failed quality checks; run data_quality_report.py')
    if frame[frame.minutes>0].duplicated(['player_id','game_date']).any():
        raise ValueError('Multiple player games on one calendar date: date-group aggregation required')
    return frame


def build_features(history,config,upcoming=None):
    """Upcoming is a list of schedule/roster rows, with outcomes left missing.

    Historical rows require known minutes >0. Predictions are conditional on participation.
    All transforms shift before rolling; one row per player/date is enforced.
    """
    data=history[history.minutes>0].copy()
    if upcoming is not None:
        incoming=pd.DataFrame(upcoming); incoming['game_date']=pd.to_datetime(incoming.game_date).dt.normalize()
        # Never allow target-day data into any context, including other players/teams.
        cutoff=incoming.game_date.min(); data=data[data.game_date<cutoff]
        data=pd.concat([data,incoming],ignore_index=True)
    data=data.sort_values(['player_id','game_date','game_id']).reset_index(drop=True)
    if data.duplicated(['player_id','game_date']).any(): raise ValueError('Duplicate player/date')
    group=data.groupby('player_id',sort=False)
    out=data[['player_id','game_id','game_date','season','team_id','opponent_team_id','is_home','postseason']].copy()
    out['history_games']=group.cumcount()
    features=['is_home','postseason','history_games']
    for col in BASIC+ADVANCED:
        if len(out.columns) > 90: out = out.copy()
        for window in config['recency_windows']:
            name=f'{col}_last{window}'
            out[name]=group[col].transform(lambda x:x.shift().rolling(window,min_periods=1).mean())
            features.append(name)
        for label,method in [('std','std'),('median','median')]:
            name=f'{col}_{label}20'
            out[name]=group[col].transform(lambda x:getattr(x.shift().rolling(20,min_periods=2),method)())
            features.append(name)
        name=f'{col}_season'
        out[name]=data.groupby(['player_id','season'])[col].transform(lambda x:x.shift().expanding().mean()); features.append(name)
    out = out.copy()
    previous=group.game_date.shift()
    out['rest_days']=(data.game_date-previous).dt.days.sub(1).clip(0,7)
    out['back_to_back']=(out.rest_days==0).astype(int)
    out['three_in_four']=(data.game_date-group.game_date.shift(2)).dt.days.le(3).astype(int)
    out['team_changed']=(data.team_id!=group.team_id.shift()).astype(int)
    out['minutes_trend']=out.minutes_last3-out.minutes_last20
    out['minutes_cv']=out.minutes_std20/out.minutes_last20.replace(0,np.nan)
    out['usage_trend']=out.usage_percentage_last3-out.usage_percentage_last20
    features+=['rest_days','back_to_back','three_in_four','team_changed','minutes_trend','minutes_cv','usage_trend']
    # Reuse official team scores; box-score opponent volumes only for reconciled team totals.
    teams=team_history(history if upcoming is None else history[history.game_date<cutoff])
    context=['score','allowed','margin','pace','fga','fg3a','rebounds','assists','turnovers','fg_pct']
    for side,key in [('team','team_id'),('opponent','opponent_team_id')]:
        for w in [5,10,20]:
            for col in context:
                name=f'{side}_{col}_last{w}'; features.append(name); out[name]=np.nan
        name=f'{side}_rest'; features.append(name);out[name]=np.nan
        # searchsorted excludes all same-calendar-date games, including historical replay.
        for team_id,idx in data.groupby(key).groups.items():
            t=teams[teams.team_id==team_id].sort_values('game_date')
            if t.empty: continue
            dates=t.game_date.to_numpy(); positions=np.searchsorted(dates,data.loc[idx,'game_date'].to_numpy(),side='left')-1
            valid=positions>=0; target_idx=np.array(idx)[valid]; pos=positions[valid]
            for w in [5,10,20]:
                rolling=t[context].rolling(w,min_periods=1).mean()
                for col in context: out.loc[target_idx,f'{side}_{col}_last{w}']=rolling[col].to_numpy()[pos]
            out.loc[target_idx,name]=np.clip((data.loc[target_idx,'game_date'].to_numpy()-dates[pos])/np.timedelta64(1,'D')-1,0,7)
    out['expected_margin_context']=out.team_margin_last10-out.opponent_margin_last10
    out['pace_context']=(out.team_pace_last10+out.opponent_pace_last10)/2
    features+=['expected_margin_context','pace_context']
    out = out.copy()
    for col in BASIC: out['target_'+col]=data[col]
    for col,parts in COMBOS.items(): out['target_'+col]=data[parts].sum(axis=1,min_count=len(parts))
    out=out.loc[out.history_games>=config['min_history']].copy()
    return out,features


def team_history(history):
    h=history[history.minutes>0].copy()
    h['score']=np.where(h.is_home==1,h.home_team_score,h.visitor_team_score)
    h['allowed']=np.where(h.is_home==1,h.visitor_team_score,h.home_team_score)
    agg={c:'sum' for c in ['points','fga','fg3a','rebounds','assists','turnovers','fgm']}
    agg.update(score='first',allowed='first',pace='mean',game_date='first',season='first',opponent_team_id='first',is_home='first')
    t=h.groupby(['game_id','team_id'],as_index=False).agg(agg)
    complete=t.points.eq(t.score)
    for col in ['fga','fg3a','rebounds','assists','turnovers','fgm']: t.loc[~complete,col]=np.nan
    t['fg_pct']=t.fgm/t.fga.replace(0,np.nan);t['margin']=t.score-t.allowed
    return t


def upcoming_features(history,config,player,game):
    home=player['team_id']==game['home_team']['id']; opp=game['visitor_team'] if home else game['home_team']
    incoming=dict(player_id=player['player_id'],game_id=game['id'],team_id=player['team_id'],opponent_team_id=opp['id'],
                  is_home=int(home),postseason=int(game.get('postseason',False)),season=game['season'],game_date=game['date'][:10])
    frame,columns=build_features(history,config,[incoming])
    row=frame[frame.game_id==game['id']]
    if len(row)!=1: raise ValueError('INSUFFICIENT_HISTORY: at least 20 prior appearances required')
    return row,columns
