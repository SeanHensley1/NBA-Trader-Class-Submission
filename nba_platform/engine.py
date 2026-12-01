"""Local query orchestration, evidence-based explanations and durable results."""
import json
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
import numpy as np
from .config import utc_now
from .storage import connect,digest,json_text,initialize
from .query import parse_query,resolve_player
from .predictions import freshness_issues
from .data import pregame
from .prop_features import load_history,upcoming_features
from .prop_models import load_suite
from .features import FeatureBuilder,load_model


def availability(config,player,game,as_of=None):
    stamp=as_of or utc_now()
    with connect(config['database'],readonly=True) as c:
        batch=c.execute('SELECT captured_at FROM injury_batches WHERE captured_at<=? ORDER BY captured_at DESC LIMIT 1',(stamp,)).fetchone()
        injuries=[dict(r) for r in c.execute('SELECT * FROM injury_snapshots WHERE captured_at=?',(batch[0] if batch else None,))]
        roster_stamp=c.execute('SELECT MAX(captured_at) FROM roster_snapshots WHERE team_id=? AND captured_at<=?',(player['team_id'],stamp)).fetchone()[0]
        teammates={r['player_id']:r['player_name'] for r in c.execute('SELECT * FROM roster_snapshots WHERE team_id=? AND captured_at=?',(player['team_id'],roster_stamp))}
        lineup=c.execute('SELECT * FROM lineup_snapshots WHERE game_id=? AND team_id=? AND captured_at<=? ORDER BY captured_at DESC LIMIT 1',
                         (game['id'],player['team_id'],stamp)).fetchone()
    target=next((r for r in injuries if r['player_id']==player['player_id']),{})
    affected=[{'player_id':r['player_id'],'name':teammates[r['player_id']],'status':r['status']} for r in injuries if r['player_id'] in teammates and r['player_id']!=player['player_id']]
    lineup_payload=json.loads(lineup['payload_json']) if lineup else None
    return {'target_status':target.get('status') or ('Not listed' if batch else 'Unknown'),
            'injury_captured_at':batch[0] if batch else None,'teammates':affected,
            'lineup_status':lineup['status'] if lineup else 'Unknown','lineup':lineup_payload,
            'lineup_captured_at':lineup['captured_at'] if lineup else None,
            'availability_hash':digest([target.get('status'),affected,lineup_payload])}


def invalidate_changed_context(config):
    """Invalidate cached decisions after current availability refresh, without deleting history."""
    with connect(config['database'],readonly=True) as c:
        old=[dict(r) for r in c.execute('SELECT * FROM prop_predictions WHERE valid=1 AND game_id IS NOT NULL')]
        games={r['game_id']:json.loads(r['raw_json']) for r in c.execute('SELECT game_id,raw_json FROM schedule_games')}
    changed=[]
    for row in old:
        game=games.get(row['game_id'])
        if not game:continue
        if not pregame(game):
            changed.append((utc_now(),'GAME_NO_LONGER_PREGAME',row['prediction_id']));continue
        context=availability(config,row,game)
        old_hash=json.loads(row['context_json']).get('availability',{}).get('availability_hash')
        if old_hash!=context['availability_hash']:
            changed.append((utc_now(),'AVAILABILITY_CHANGED',row['prediction_id']))
    with connect(config['database']) as c:
        c.executemany('UPDATE prop_predictions SET valid=0,invalidated_at=?,invalidation_reason=? WHERE prediction_id=?',changed)
    return len(changed)


def recommendation(status,probabilities,risks,settings):
    if 'PLAYER_OUT' in risks: return 'INVALID'
    if status!='VALIDATED' or risks or probabilities is None: return 'PASS'
    threshold=settings.get('minimum_probability')
    if threshold is None: return 'PASS'
    if not .5<threshold<1: raise ValueError('minimum_probability must be greater than .5 and less than 1')
    if probabilities['over']>=threshold:return 'OVER'
    if probabilities['under']>=threshold:return 'UNDER'
    return 'PASS'


class QueryEngine:
    def __init__(self,config,offline=False,feature_provider=None):
        self.config=config;self.offline=offline;self.previous_id=None
        self.feature_provider=feature_provider or upcoming_features
        self.history=None;self.history_as_of=None;self.player_refreshes={}
        initialize(config)

    def players(self):
        with connect(self.config['database'],readonly=True) as c:
            saved=[dict(player_id=r['player_id'],player_name=f"{r['first_name']} {r['last_name']}",team_id=r['team_id'],team_name=r['team_name']) for r in c.execute('SELECT * FROM players')]
            current=[dict(r) for r in c.execute('''SELECT r.* FROM roster_snapshots r WHERE captured_at=(
                SELECT MAX(s.captured_at) FROM roster_snapshots s WHERE s.player_id=r.player_id)''')]
        return list({p['player_id']:p for p in saved+current}.values())

    def refresh_context(self):
        """Refresh availability/schedule when older than 5 minutes, independently of stats."""
        if self.offline:return
        from .api import NBAClient
        from .data import discover_games,discover_rosters,update_injuries
        from .collection import refresh_lineups
        from .storage import freshness
        with connect(self.config['database'],readonly=True) as c:
            rows=[dict(r) for r in c.execute('SELECT * FROM data_freshness')]
        by={r['source']:r for r in rows};now=datetime.now(timezone.utc)
        if all(s in by and by[s]['status']=='OK' and by[s]['last_success'] and
               0<=(now-datetime.fromisoformat(by[s]['last_success'])).total_seconds()<300
               for s in ['injuries','rosters','schedule','lineups']): return
        client=NBAClient(self.config)
        try:
            update_injuries(self.config,client)
            games=discover_games(self.config,client)
            discover_rosters(self.config,client,games)
            refresh_lineups(self.config,client,games)
        except Exception as exc:
            with connect(self.config['database']) as c:
                for source in ['injuries','rosters','schedule']:freshness(c,source,False,error=str(exc))
            raise

    def refresh_player_game(self,player):
        """Find this player's next game even if other NBA teams play earlier."""
        if self.offline:return player
        cached=self.player_refreshes.get(player['player_id'])
        if cached and (datetime.now(timezone.utc)-cached[0]).total_seconds()<300:return cached[1]
        from datetime import timedelta
        from .config import today
        from .api import NBAClient
        from .data import save_schedule,discover_rosters
        from .collection import refresh_lineups
        from .storage import freshness
        client=NBAClient(self.config)
        current=client.all('/v1/players/active',{'player_ids[]':[player['player_id']]})
        exact=[p for p in current if p['id']==player['player_id']]
        if len(exact)!=1:raise ValueError('Player is not on a verified current active roster')
        p=exact[0];team=p['team']
        player=dict(player_id=p['id'],player_name=p['first_name']+' '+p['last_name'],team_id=team['id'],team_name=team['full_name'])
        start=today(self.config);games=[]
        for offset in range(0,self.config['prediction_horizon_days']+1,14):
            lo=start+timedelta(days=offset);hi=min(start+timedelta(days=self.config['prediction_horizon_days']),lo+timedelta(days=13))
            fetched=client.all('/v1/games',{'team_ids[]':[team['id']],'start_date':str(lo),'end_date':str(hi)})
            with connect(self.config['database']) as c:save_schedule(c,fetched,utc_now())
            games=sorted([g for g in fetched if pregame(g)],key=lambda g:g['datetime'])
            if games:break
        with connect(self.config['database']) as c:freshness(c,'schedule',True,{'player_game_search':player['player_id']})
        if games:
            discover_rosters(self.config,client,[games[0]]);refresh_lineups(self.config,client,[games[0]])
        self.player_refreshes[player['player_id']]=(datetime.now(timezone.utc),player)
        return player

    def ask(self,text):
        parsed=parse_query(text)
        if parsed.prop not in self.config['enabled_props']:raise ValueError('This prop is disabled in config.json')
        refresh_error=None
        try:self.refresh_context()
        except Exception as exc:refresh_error=str(exc)
        player=resolve_player(parsed.name,self.players(),self.previous_id)
        try:player=self.refresh_player_game(player)
        except Exception as exc:refresh_error=str(exc)
        self.previous_id=player['player_id']
        with connect(self.config['database'],readonly=True) as c:
            fresh=[dict(r) for r in c.execute('SELECT * FROM data_freshness')]
            schedules=[json.loads(r[0]) for r in c.execute('SELECT raw_json FROM schedule_games WHERE home_team_id=? OR away_team_id=? ORDER BY game_date,tipoff_at',(player['team_id'],player['team_id']))]
        games=[g for g in schedules if pregame(g)]
        game=games[0] if games else None
        risks=[]; support=[];context={};confidence={};features=None;probs=None;projection=None
        status='NOT_READY';version=None;expected_minutes=None;state={'target_status':'Unknown','lineup_status':'Unknown','availability_hash':None}
        if self.offline:risks.append('OFFLINE_CONTEXT_NOT_VERIFIED')
        if refresh_error:risks.append('REFRESH_FAILED');context['refresh_error']=refresh_error
        stale=freshness_issues(self.config,fresh)
        if stale:risks.append('STALE_DATA');context['freshness_issues']=stale
        if game is None:risks.append('NO_UPCOMING_GAME')
        else:
            state=availability(self.config,player,game);context['availability']=state
            target=state['target_status'].lower()
            if target=='out':risks.append('PLAYER_OUT')
            elif target not in ('not listed','available'):risks.append('INJURY_UNCERTAINTY')
            if state['teammates']:
                risks.append('TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED')
            lineup_stale=freshness_issues(self.config,fresh,('lineups',))
            if self.config['recommendations']['require_lineup'] and (state['lineup_status']=='Unknown' or lineup_stale):
                risks.append('LINEUP_UNKNOWN_OR_STALE')
            # Ensure roster was confirmed for this team in the newest roster batch.
            with connect(self.config['database'],readonly=True) as c:
                roster_fresh=c.execute('SELECT MAX(captured_at) FROM roster_snapshots WHERE team_id=?',(player['team_id'],)).fetchone()[0]
                on_roster=c.execute('SELECT 1 FROM roster_snapshots WHERE player_id=? AND team_id=? AND captured_at=?',
                                    (player['player_id'],player['team_id'],roster_fresh)).fetchone()
            if not on_roster:risks.append('ROSTER_NOT_CONFIRMED')
            if 'PLAYER_OUT' not in risks:
                try:
                    suite,registered=load_suite(self.config,parsed.prop)
                    if suite is None: risks.append('MODEL_NOT_READY')
                    else:
                        status=registered['status'];version=registered['model_version']
                        if status!='VALIDATED':risks.append('MODEL_NOT_VALIDATED')
                        stats_as_of=next((r['last_success'] for r in fresh if r['source']=='games'),None)
                        if self.history is None or self.history_as_of!=stats_as_of:
                            self.history=load_history(self.config);self.history_as_of=stats_as_of
                        row,columns=self.feature_provider(self.history,self.config,player,game)
                        if columns!=suite.columns:raise ValueError('Feature schema changed; retrain a new model version')
                        features=json.loads(row[columns].to_json(orient='records'))[0]
                        means=suite.all_projections(row);projection=float(means[parsed.prop][0]);expected_minutes=float(means['minutes'][0])
                        probs=suite.probabilities(means,row,parsed.prop,parsed.line)
                        metrics=suite.metadata['targets'][parsed.prop]
                        samples=suite.samples(means,0,parsed.prop,expected_minutes,'conditional')
                        confidence={'method':'Measured holdout error and calibration; no synthetic confidence percentage',
                                    'mae':metrics['continuous']['mae'],'brier':metrics['probability']['brier'],
                                    'ece':metrics['probability']['ece'],'test_rows':metrics['test_rows'],
                                    'empirical_80_percent_interval':np.quantile(samples,[.1,.9]).tolist(),
                                    'interval_note':'Empirical residual interval, not a coverage guarantee',
                                    'minutes_cv':features.get('minutes_cv')}
                        context.update(projections={t:float(v[0]) for t,v in means.items()},pace=features['pace_context'],
                                       expected_margin_context=features['expected_margin_context'],blowout_probability=None,
                                       primary_defender='Unknown',matchup_evidence='Team-level historical context only')
                        support.extend([{'code':'EXPECTED_MINUTES','value':expected_minutes},
                                        {'code':'EXPECTED_FGA','value':float(means['fga'][0])},
                                        {'code':'EXPECTED_3PA','value':float(means['fg3a'][0])},
                                        {'code':'RECENT_MINUTES_VOLATILITY','value':features.get('minutes_std20')},
                                        {'code':'PACE_CONTEXT','value':features.get('pace_context')}])
                        if not min(suite.lines[parsed.prop])<=parsed.line<=max(suite.lines[parsed.prop]):risks.append('LINE_OUTSIDE_VALIDATION_RANGE')
                        age=(datetime.now(timezone.utc).date()-datetime.fromisoformat(registered['validation_end']).date()).days
                        if age>self.config['recommendations']['max_model_age_days']:risks.append('MODEL_VALIDATION_STALE')
                        if features['team_changed']:risks.append('TEAM_CHANGE')
                        cv_limit=self.config['recommendations']['max_minutes_cv']
                        if cv_limit is not None and features.get('minutes_cv') is not None and features['minutes_cv']>cv_limit:risks.append('UNSTABLE_MINUTES')
                        # Keep the incumbent as a separately labeled points benchmark.
                        if parsed.prop=='points':
                            model,_=load_model(self.config);frame=FeatureBuilder(self.config,model).build(player,game)
                            direct=float(model.predict(frame)[0]);context['incumbent_v3_points']=direct
                            context['points_disagreement']=abs(direct-projection)
                            structural=suite._predict_target(row,'points','structural')
                            context['structural_points']=float(structural[0])
                            limit=self.config['recommendations']['disagreement_threshold']
                            if limit is not None and abs(direct-projection)>limit:risks.append('MODEL_DISAGREEMENT')
                except Exception as exc:
                    risk = ('INSUFFICIENT_HISTORICAL_DATA'
                            if isinstance(exc, ValueError) and str(exc).startswith('INSUFFICIENT_HISTORY:')
                            else 'MODEL_OR_FEATURE_ERROR')
                    risks.append(risk);context['model_error']=f'{type(exc).__name__}: {exc}'
                    probs=None;projection=None;status='NOT_READY'
        if game is not None and not pregame(game):
            risks.append('GAME_NO_LONGER_PREGAME');probs=None;projection=None;status='NOT_READY'
        if self.config['recommendations']['minimum_probability'] is None:risks.append('NO_RECOMMENDATION_THRESHOLD_CONFIGURED')
        risks=list(dict.fromkeys(risks));result=recommendation(status,probs,risks,self.config['recommendations'])
        home=game and player['team_id']==game['home_team']['id'];opponent=(game['visitor_team'] if home else game['home_team']) if game else {}
        response=dict(prediction_id=str(uuid4()),created_at=utc_now(),player_id=player['player_id'],player_name=player['player_name'],
           game_id=game['id'] if game else None,game_date=game['date'][:10] if game else None,team_id=player['team_id'],
           opponent_team_id=opponent.get('id'),team_name=player.get('team_name'),opponent_name=opponent.get('full_name'),is_home=int(bool(home)),
           prop_type=parsed.prop,user_line=parsed.line,projection=projection,over_probability=probs['over'] if probs else None,
           under_probability=probs['under'] if probs else None,push_probability=probs['push'] if probs else None,
           recommendation=result,model_version=version,model_status=status,confidence_json=json_text(confidence),
           expected_minutes=expected_minutes,injury_status=state['target_status'],lineup_status=state['lineup_status'],prediction_stage='PREGAME',
           context_json=json_text(context),supporting_json=json_text(support),risks_json=json_text(risks),
           freshness_json=json_text(fresh),features_json=json_text(features))
        identity={k:response[k] for k in ['game_id','player_id','prop_type','user_line','model_version','features_json','recommendation','risks_json']}
        identity['availability']=state['availability_hash'];response['input_hash']=digest(identity)
        with connect(self.config['database']) as c:
            # Changed player/teammate/lineup evidence invalidates prior saved decisions.
            for old in c.execute('SELECT prediction_id,context_json FROM prop_predictions WHERE game_id=? AND player_id=? AND valid=1',(response['game_id'],player['player_id'])).fetchall():
                old_hash=json.loads(old['context_json']).get('availability',{}).get('availability_hash')
                if old_hash!=state['availability_hash']:
                    c.execute("UPDATE prop_predictions SET valid=0,invalidated_at=?,invalidation_reason='AVAILABILITY_CHANGED' WHERE prediction_id=?",(utc_now(),old['prediction_id']))
            previous=c.execute('SELECT valid,invalidated_at FROM prop_predictions WHERE input_hash=?',(response['input_hash'],)).fetchone()
            if previous and not previous['valid']:
                response['input_hash']=digest([response['input_hash'],previous['invalidated_at']])
            fields=list(response)
            c.execute(f"INSERT OR IGNORE INTO prop_predictions({','.join(fields)}) VALUES({','.join('?' for _ in fields)})",list(response.values()))
            stored=c.execute('SELECT prediction_id FROM prop_predictions WHERE input_hash=?',(response['input_hash'],)).fetchone()
            response['prediction_id']=stored[0]
        return response


def format_response(r):
    lines=[f"\n{r['player_name']} — {r['prop_type'].upper()} {r['user_line']:g}",
           f"{r['team_name']} vs {r['opponent_name'] or 'Unknown opponent'} | {r['game_date'] or 'No verified upcoming game'}"]
    if r['projection'] is not None:lines.append(f"Projection: {r['projection']:.2f}")
    if r['over_probability'] is not None:
        lines.append(f"Over: {r['over_probability']:.1%} | Under: {r['under_probability']:.1%} | Push: {r['push_probability']:.1%}")
    else:lines.append('Probabilities: unavailable')
    model_label = ('not evaluated (player Out)' if r['injury_status'] == 'Out' and not r['model_version']
                   else r['model_version'] or 'not trained')
    lines.extend([f"Recommendation: {r['recommendation']}",f"Model: {model_label} | {r['model_status']}",
                  f"Availability: {r['injury_status']} | Lineup: {r['lineup_status']}"])
    context=json.loads(r['context_json']);confidence=json.loads(r['confidence_json'])
    if confidence:
        lines.append(f"Measured confidence: holdout MAE {confidence['mae']:.2f}, Brier {confidence['brier']:.3f}, calibration error {confidence['ece']:.3f}")
        lower,upper=confidence['empirical_80_percent_interval']
        lines.append(f"Empirical 80% interval: {lower:.1f}–{upper:.1f} | Holdout appearances: {confidence['test_rows']}")
    affected=context.get('availability',{}).get('teammates',[])
    if affected:lines.append('Teammate availability: '+', '.join(f"{p['name']} ({p['status']})" for p in affected))
    if 'primary_defender' in context:lines.append('Primary defender: '+context['primary_defender'])
    for factor in json.loads(r['supporting_json']):
        if factor['value'] is not None:lines.append(f"  {factor['code']}: {factor['value']:.2f}")
    if 'incumbent_v3_points' in context:lines.append(f"V3 incumbent: {context['incumbent_v3_points']:.2f} | Structural candidate: {context['structural_points']:.2f}")
    for reason in json.loads(r['risks_json']):lines.append('  PASS/RISK: '+reason)
    for key in ['refresh_error','model_error']:
        if key in context:lines.append(context[key])
    freshness=json.loads(r['freshness_json'])
    for row in freshness:
        if row['source'] in ['games','injuries','lineups']:lines.append(f"  {row['source']} last success: {row['last_success'] or 'never'} ({row['status']})")
    lines.append('Probabilities are conditional on playing; no injury or defender adjustment has been invented.')
    return '\n'.join(lines)
