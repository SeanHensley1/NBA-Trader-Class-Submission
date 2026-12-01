"""Strictly prior-date research features. Missing evidence stays NaN."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from nba_platform.storage import connect
from nba_platform.prop_features import build_features, ADVANCED


def raw_rows(config, family, directory):
    with connect(config['database'], readonly=True) as c:
        rows = [json.loads(r[0]) for r in c.execute('SELECT payload_json FROM raw_stat_records WHERE family=?', (family,))]
    path = Path(directory) / (family + '.json')
    if path.exists(): rows += json.loads(path.read_text()).get('rows', [])
    return list({str(r.get('id', json.dumps(r, sort_keys=True))): r for r in rows}.values())


def prior_join(left, right, key, fields):
    """Match last strictly earlier dated aggregate, including on historical replay."""
    result = pd.DataFrame(np.nan, index=left.index, columns=fields)
    for value, idx in left.groupby(key).groups.items():
        r = right[right[key] == value].sort_values('game_date')
        if r.empty: continue
        pos = np.searchsorted(r.game_date.to_numpy(), left.loc[idx, 'game_date'].to_numpy(), side='left')-1
        valid = pos >= 0
        result.loc[np.asarray(idx)[valid], fields] = r[fields].to_numpy()[pos[valid]]
    return result


def build_research_features(history, config, directory):
    frame, original = build_features(history, config)
    frame = frame.sort_values(['game_date', 'player_id']).reset_index(drop=True)
    basic = [c for c in original if not c.startswith(tuple(a+'_' for a in ADVANCED))
             and not c.startswith(('team_', 'opponent_', 'pace_', 'expected_margin')) and c != 'usage_trend']
    pace = [c for c in original if c.startswith(('team_pace_', 'opponent_pace_'))] + ['pace_context']
    role = [c for c in original if c.startswith(('usage_percentage_', 'touches_', 'passes_', 'possessions_'))] + ['usage_trend']
    # Match the OTHER team's observed totals to the defense being evaluated.
    h = history[history.minutes > 0].copy()
    totals = h.groupby(['game_id', 'team_id']).agg(game_date=('game_date','first'),
        points=('points','sum'), fga=('fga','sum'), fg3a=('fg3a','sum'), assists=('assists','sum'),
        turnovers=('turnovers','sum'), fgm=('fgm','sum'), rebounds=('rebounds','sum'),
        opponent_team_id=('opponent_team_id','first'), is_home=('is_home','first'),
        home_score=('home_team_score','first'), away_score=('visitor_team_score','first')).reset_index()
    totals['complete'] = totals.points == np.where(totals.is_home, totals.home_score, totals.away_score)
    defense_rows = totals.sort_values('game_date').copy()
    defense = []
    for source in ['fga','fg3a','assists','turnovers','rebounds']:
        name = 'def_allowed_'+source+'_10'; defense.append(name)
        defense_rows[name] = defense_rows[source].where(defense_rows.complete)
        defense_rows[name] = defense_rows.groupby('opponent_team_id')[name].transform(lambda x:x.rolling(10,min_periods=3).mean())
    defense += [c for c in original if c.startswith('opponent_allowed_')]
    new = [c for c in defense if c.startswith('def_')]
    frame[new] = prior_join(frame, defense_rows, 'opponent_team_id', new)
    tracking = []
    raw = {}
    dates = history[['game_id','game_date']].drop_duplicates('game_id')
    mapping = {'passing':['potential_ast','passes_made'], 'drives':['drives','drive_fga'],
               'possessions':['touches','time_of_poss']}
    for family, fields in mapping.items():
        rows = raw_rows(config, family, directory); raw[family] = rows
        if not rows:
            for field in fields:
                col = 'tracking_'+field+'_10'; frame[col] = np.nan; tracking.append(col)
            continue
        r = pd.DataFrame([dict(game_id=x['game_id'],player_id=x['player_id'],
                             **{f:x.get('stats',{}).get(f) for f in fields}) for x in rows])
        r = r.drop_duplicates(['game_id','player_id']).merge(dates,on='game_id').sort_values('game_date')
        cols = []
        for field in fields:
            col = 'tracking_'+field+'_10'; cols.append(col);tracking.append(col)
            r[col] = r.groupby('player_id')[field].transform(lambda x:pd.to_numeric(x,errors='coerce').rolling(10,min_periods=3).mean())
        frame[cols] = prior_join(frame,r,'player_id',cols)
    # Historical offensive matchup profile; never selects an upcoming defender.
    matchups = raw_rows(config,'matchups',directory); raw['matchups'] = matchups
    matchup_cols = ['matchup_fga_per_min','matchup_points_per_min','matchup_turnovers_per_min']
    if matchups:
        r = pd.DataFrame([dict(game_id=x['game_id'],player_id=x['player_id'],
            seconds=x['stats'].get('matchup_seconds'), fga=x['stats'].get('matchup_field_goals_attempted'),
            points=x['stats'].get('player_points'), turnovers=x['stats'].get('matchup_turnovers')) for x in matchups])
        r = r.groupby(['game_id','player_id'],as_index=False)[['seconds','fga','points','turnovers']].sum(min_count=1)
        r = r.merge(dates,on='game_id').sort_values('game_date')
        denom = r.groupby('player_id').seconds.transform(lambda x:x.rolling(10,min_periods=3).sum())/60
        for source,col in zip(['fga','points','turnovers'],matchup_cols):
            numer = r.groupby('player_id')[source].transform(lambda x:x.rolling(10,min_periods=3).sum())
            r[col] = numer/denom.where(denom>=30)
        frame[matchup_cols] = prior_join(frame,r,'player_id',matchup_cols)
    else:
        for c in matchup_cols: frame[c] = np.nan
    # Retrospective five-player combination aggregates, lagged by date.
    # This is not a causal on/off estimate or an upcoming lineup assignment.
    lineup_cols=['lineup_prior_on_off_net_10','lineup_prior_on_minutes_10']
    lineup_path=Path(directory)/'lineup_stats.json'
    lineups=json.loads(lineup_path.read_text()).get('rows',[]) if lineup_path.exists() else []
    rows=[]
    groups={}
    for r in lineups:groups.setdefault((r['game_id'],r['team_id']),[]).append(r)
    for (gid,tid),records in groups.items():
        players={p for r in records for p in r.get('player_ids',[])}
        for pid in players:
            on=[r for r in records if pid in r.get('player_ids',[])];off=[r for r in records if pid not in r.get('player_ids',[])]
            def net(items):
                pairs=[(r['stats'].get('net_rating'),r['stats'].get('poss')) for r in items]
                pairs=[(v,n) for v,n in pairs if v is not None and n is not None and n>0]
                return sum(v*n for v,n in pairs)/sum(n for v,n in pairs) if pairs else np.nan
            rows.append(dict(game_id=gid,player_id=pid,lineup_prior_on_off_net_10=net(on)-net(off),
                             lineup_prior_on_minutes_10=sum(r.get('stats',{}).get('min') or 0 for r in on)))
    if rows:
        r=pd.DataFrame(rows).merge(dates,on='game_id').sort_values('game_date')
        for col in lineup_cols:r[col]=r.groupby('player_id')[col].transform(lambda x:x.rolling(10,min_periods=3).mean())
        frame[lineup_cols]=prior_join(frame,r,'player_id',lineup_cols)
    else:
        for col in lineup_cols:frame[col]=np.nan
    families = dict(basic=basic, pace=pace, defense=defense, role=role,
                    tracking=tracking, matchup=matchup_cols,lineup=lineup_cols)
    coverage = []
    for family,cols in families.items():
        for col in cols:
            for label,subset in [('all',frame),('current_season',frame[frame.season==frame.season.max()])]:
                present = subset[col].notna(); seen = subset.loc[present,'game_date']
                coverage.append(dict(family=family,feature=col,period=label,rows=len(subset),
                    covered=int(present.sum()),coverage_pct=100*float(present.mean()),
                    earliest=str(seen.min().date()) if len(seen) else None,
                    latest=str(seen.max().date()) if len(seen) else None,
                    missingness='NaN: unavailable history, incomplete team totals or minimum-history gate; never filled with zero'))
    return frame, families, pd.DataFrame(coverage), raw


def game_frame(history):
    """Official scores from either observed team; one row per completed game."""
    g = history.sort_values('game_date').drop_duplicates('game_id').copy()
    g['home_id'] = np.where(g.is_home,g.team_id,g.opponent_team_id)
    g['away_id'] = np.where(g.is_home,g.opponent_team_id,g.team_id)
    g['margin'] = g.home_team_score-g.visitor_team_score
    g['total'] = g.home_team_score+g.visitor_team_score
    g = g[['game_id','game_date','season','home_id','away_id','margin','total','home_team_score','visitor_team_score']].reset_index(drop=True)
    teams = []
    for side in ['home','away']:
        t = g[['game_id','game_date','season']].copy(); t['team_id'] = g[side+'_id']
        t['score'] = g.home_team_score if side=='home' else g.visitor_team_score
        t['allowed'] = g.visitor_team_score if side=='home' else g.home_team_score
        teams.append(t)
    t = pd.concat(teams).sort_values('game_date').reset_index(drop=True)
    pace = history.groupby(['game_id','team_id'],as_index=False).pace.mean()
    t=t.merge(pace,on=['game_id','team_id'],how='left');t['margin']=t.score-t.allowed
    fields=[]
    for stat in ['score','allowed','margin','pace']:
        col=stat+'_10';fields.append(col)
        t[col]=t.groupby('team_id')[stat].transform(lambda x:x.rolling(10,min_periods=3).mean())
        col=stat+'_season';fields.append(col)
        t[col]=t.groupby(['team_id','season'])[stat].transform(lambda x:x.expanding(min_periods=3).mean())
    # Previous date is numeric to retain strict prior matching.
    t['last_date']=t.game_date.astype('int64')/86400e9;fields.append('last_date')
    cols=[]
    for side in ['home','away']:
        left=g[['game_date']].copy();left['team_id']=g[side+'_id']
        joined=prior_join(left,t,'team_id',fields)
        for f in fields:
            col=side+'_'+f;cols.append(col)
            g[col]=(g.game_date.astype('int64')/86400e9-joined[f]-1).clip(0,7) if f=='last_date' else joined[f]
    return g,cols
