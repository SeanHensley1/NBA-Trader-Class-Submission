"""Evidence-limited co-player and defender scenarios; no production adjustments."""
import numpy as np
import pandas as pd


def shrunk_effect(with_values, without_values, prior_strength=20, minimum=10):
    """Descriptive association, not a causal injury effect."""
    a=np.asarray(with_values,dtype=float);b=np.asarray(without_values,dtype=float)
    a=a[np.isfinite(a)];b=b[np.isfinite(b)]
    n=min(len(a),len(b))
    if n<minimum:return dict(effect=0.,weight=0.,with_n=len(a),without_n=len(b),status='LOW_SAMPLE')
    weight=n/(n+prior_strength)
    return dict(effect=float(weight*(b.mean()-a.mean())),weight=weight,with_n=len(a),without_n=len(b),status='EXPERIMENTAL')


def teammate_study(history, cutoff):
    """Observed co-participation only. Unknown absence reasons never become injuries."""
    h=history[(history.game_date<pd.Timestamp(cutoff))&(history.minutes>0)].copy()
    # Restrict comparisons to scored-complete team games and same team-season.
    total=h.groupby(['game_id','team_id']).points.transform('sum')
    score=np.where(h.is_home,h.home_team_score,h.visitor_team_score)
    h=h[total==score]
    rows=[]
    for (team,season),group in h.groupby(['team_id','season']):
        leaders=group.groupby('player_id').minutes.sum().nlargest(3).index
        for pid,p in group.groupby('player_id'):
            if len(p)<25:continue
            for mate in leaders:
                if pid==mate:continue
                other=group[group.player_id==mate]
                # Bracket by observed same-team participation to avoid obvious trade intervals.
                eligible=p[(p.game_date>=other.game_date.min())&(p.game_date<=other.game_date.max())]
                active=eligible.game_id.isin(other.game_id)
                for target in ['minutes','fga','fg3a','assists','rebounds','usage_percentage']:
                    result=shrunk_effect(eligible.loc[active,target],eligible.loc[~active,target])
                    rows.append(dict(player_id=int(pid),teammate_id=int(mate),team_id=int(team),season=int(season),target=target,
                        **result,absence_reason='UNKNOWN: observed nonparticipation, not verified pregame absence',
                        eligible_for_pregame_model=False))
    return pd.DataFrame(rows)


def evaluate_prop_with_defender_scenario(player, prop, line, defender, *, history, matchups,
                                        as_of, baseline_projection, opponent_team_id=None):
    """Experimental rate evidence. Never invents an assignment or calibrated scenario odds.

    Matchup minutes are partial exposure, not a full-game primary-defender assignment.
    Consequently evidence is returned as a rate, not multiplied by all predicted minutes.
    """
    key={'points':'player_points','fga':'matchup_field_goals_attempted','fgm':'matchup_field_goals_made',
         'threes':'matchup_three_pointers_made','fg3a':'matchup_three_pointers_attempted',
         'assists':'matchup_assists','turnovers':'matchup_turnovers'}.get(prop)
    result=dict(player_id=player,defender_id=defender,prop=prop,line=line,assignment='USER_ASSUMED',
                status='EXPERIMENTAL',projection=baseline_projection,over_probability=None,under_probability=None,
                push_probability=None,numerical_adjustment_applied=False,
                reason='No validated full-game exposure/assignment model; baseline projection retained')
    h=history[history.game_date<pd.Timestamp(as_of)]
    games=set(h.game_id); records=[r for r in matchups if r['game_id'] in games]
    player_history=h[h.player_id==player]
    if key is None or player_history.empty:return dict(result,fallback='PLAYER_BASELINE',sample_games=0)
    baseline_rate=float(player_history[prop].sum()/player_history.minutes.sum())
    # Role derives only from earlier appearances.
    role=h.groupby('player_id').minutes.mean().ge(30)
    high=bool(role.get(player,False))
    team_players=set(h[h.team_id==opponent_team_id].player_id) if opponent_team_id else set()
    levels=[('PLAYER_VS_DEFENDER',[r for r in records if r['player_id']==player and r['opponent_player_id']==defender]),
            ('DEFENDER_VS_SIMILAR_ROLE',[r for r in records if r['opponent_player_id']==defender and bool(role.get(r['player_id'],False))==high]),
            ('OPPONENT_TEAM_PROFILE',[r for r in records if r['opponent_player_id'] in team_players])]
    for label,rows in levels:
        rows=[r for r in rows if r.get('stats',{}).get(key) is not None and r['stats'].get('matchup_seconds',0)>0]
        seconds=sum(r['stats']['matchup_seconds'] for r in rows);n=len({r['game_id'] for r in rows})
        if n<10 or seconds<1800:continue
        exposure=seconds/60;weight=exposure/(exposure+120)
        rate=sum(r['stats'][key] for r in rows)/exposure
        return dict(result,fallback=label,sample_games=n,matchup_minutes=exposure,shrinkage_weight=weight,
                    shrunk_stat_per_minute=weight*rate+(1-weight)*baseline_rate)
    return dict(result,fallback='PLAYER_BASELINE',sample_games=len({r['game_id'] for r in levels[0][1]}),shrinkage_weight=0.)


def lineup_profiles(rows, game_dates):
    """Five-player combination exposure/rating, not reconstructed possession stints."""
    result=[]
    for r in rows:
        s=r.get('stats',{});players=r.get('player_ids',[])
        if len(players)!=5:continue
        result.append(dict(game_id=r['game_id'],game_date=game_dates.get(r['game_id']),team_id=r['team_id'],
            players=','.join(map(str,sorted(players))),minutes=s.get('min'),possessions=s.get('poss'),
            offensive_rating=s.get('off_rating'),defensive_rating=s.get('def_rating'),net_rating=s.get('net_rating')))
    return pd.DataFrame(result)
