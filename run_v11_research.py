"""Run isolated, immutable V1.1 chronological experiments; never activate models."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sqlite3
import contextlib
import io
import joblib
import numpy as np
import pandas as pd
from nba_platform.config import load_config, utc_now, resolve_prop_artifact, legacy_v3_dataset
from nba_platform.prop_features import load_history, COMBOS
from nba_platform.prop_models import continuous, probability_metrics, TARGETS
from nba_platform.research.features import build_research_features, game_frame
from nba_platform.research.models import FOLDS, fit, predict, crossfit, game_predictions, ResidualCalibration
from nba_platform.research.contexts import teammate_study, lineup_profiles


def v3_comparison(config, model, test, challenger, incumbent):
    from build_pregame_features import build_pregame_features, load_team_history
    with sqlite3.connect('file:'+str(config['database'])+'?mode=ro',uri=True) as c:
        c.row_factory=sqlite3.Row;teams=load_team_history(c.cursor())
    frames=[];indices=[];errors=[]
    for i,(_,r) in enumerate(test.iterrows()):
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                frame=build_pregame_features(int(r.player_id),int(r.opponent_team_id),str(r.game_date.date()),
                    int(r.season),int(r.is_home),team_id=int(r.team_id),postseason=int(r.postseason),
                    db_path=config['database'],expected_columns=list(model.feature_names_in_),team_histories=teams,write_preview=False)
            frames.append(frame);indices.append(i)
        except Exception as exc:errors.append(dict(player_id=int(r.player_id),game_id=int(r.game_id),error=str(exc)))
    if not frames:return dict(rows=0,errors=errors)
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=2):v=model.predict(pd.concat(frames))
    actual=test.target_points.to_numpy()[indices];ch=np.asarray(challenger)[indices];inc=np.asarray(incumbent)[indices]
    disagreement=abs(v-ch);error=abs(actual-ch)
    corr=float(np.corrcoef(disagreement,error)[0,1]) if len(v)>2 and disagreement.std()>0 and error.std()>0 else None
    return dict(rows=len(v),excluded=errors,v3=continuous(actual,v),incumbent_prop=continuous(actual,inc),
                challenger=continuous(actual,ch),disagreement_error_correlation=corr,
                interpretation='Association only; no disagreement penalty applied')


def dump(path, value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False,default=str))


def registry(config):
    with sqlite3.connect('file:'+str(Path(config['database']).resolve())+'?mode=ro',uri=True) as c:
        return {t:c.execute('SELECT * FROM '+t+' ORDER BY 1,2').fetchall() for t in ['model_registry','prop_model_registry']}


def upstream(frame, basic, families, fold):
    frame=frame.copy();models={};ledger=[]
    # Every downstream training row receives an out-of-time upstream prediction.
    stages=[('minutes',basic+['pred_blowout','pred_game_margin']),
            ('usage_percentage',basic+families['role']),('possessions',basic+families['role']),
            ('fga',basic+families['role']+families['pace']+families['defense']+['pred_minutes','pred_usage_percentage','pred_possessions']),
            ('fg3a',basic+families['pace']+['pred_minutes','pred_fga']),
            ('fta',basic+families['defense']+['pred_minutes','pred_fga']),
            ('fg_pct',basic+families['defense']),('three_pct',basic+families['defense']),('ft_pct',basic)]
    for target,cols in stages:
        values,model,log=crossfit(frame,'target_'+target,list(dict.fromkeys(cols)),fold)
        frame['pred_'+target]=np.clip(values,0,1) if target.endswith('pct') else np.maximum(0,values)
        models[target]=(model,list(dict.fromkeys(cols)));ledger+=log
    frame['chain_fga']=frame.pred_fga
    frame['chain_fg3a']=np.minimum(frame.pred_fg3a,frame.pred_fga)
    frame['chain_fta']=frame.pred_fta
    frame['chain_fgm']=frame.pred_fga*frame.pred_fg_pct
    frame['chain_threes']=np.minimum(frame.chain_fg3a*frame.pred_three_pct,frame.chain_fgm)
    frame['chain_ftm']=frame.pred_fta*frame.pred_ft_pct
    frame['chain_points']=2*frame.chain_fgm+frame.chain_threes+frame.chain_ftm
    return frame,models,ledger


def run(config, output, raw_directory):
    before=registry(config)
    output.mkdir(parents=True,exist_ok=False)
    history=load_history(config)
    f,families,coverage,raw=build_research_features(history,config,raw_directory)
    coverage.to_csv(output/'feature_coverage.csv',index=False)
    # Upstream targets are outcomes only, never direct prediction inputs.
    extra=history[['player_id','game_id','usage_percentage','possessions','fg_pct','fg3a','threes','ft_pct']].copy()
    extra['three_pct']=extra.threes/extra.fg3a.replace(0,np.nan)
    extra=extra[['player_id','game_id','usage_percentage','possessions','fg_pct','three_pct','ft_pct']]
    extra=extra.rename(columns={c:'target_'+c for c in extra if c not in ['player_id','game_id']})
    f=f.merge(extra,on=['player_id','game_id'],validate='one_to_one')
    f=f.dropna(subset=['target_'+t for t in TARGETS]).reset_index(drop=True)
    game,game_cols=game_frame(history)
    with sqlite3.connect('file:'+str(config['database'])+'?mode=ro',uri=True) as c:
        c.row_factory=sqlite3.Row
        paths={r['target']:resolve_prop_artifact(config,r) for r in c.execute('SELECT target,artifact_path,model_version FROM prop_model_registry WHERE active=1')}
    suites={p:joblib.load(p) for p in set(paths.values())}
    v3=joblib.load(config['model_path'])
    original=pd.read_csv(legacy_v3_dataset())
    results=[];all_predictions=[];game_reports={};ledgers=[];selection=[];manifest={};role_reports=[]
    target_order=['fga','assists','turnovers','minutes','fg3a','fta','fgm','threes','points','rebounds','ftm']
    for fold in FOLDS:
        print('FOLD',fold.name,flush=True)
        gf,gr,gm,log=game_predictions(game,game_cols,fold);game_reports[fold.name]=gr;ledgers+=log
        frame=f[f.game_date<=pd.Timestamp(fold.test_end)].copy().reset_index(drop=True)
        frame=frame.merge(gf[['game_id','pred_game_margin','pred_blowout']],on='game_id',how='left',validate='many_to_one')
        frame['pred_game_margin']=np.where(frame.is_home,frame.pred_game_margin,-frame.pred_game_margin)
        frame,components,log=upstream(frame,families['basic'],families,fold);ledgers+=log
        masks=fold.masks(frame.game_date);train,sel,bank,cal,test=[frame.loc[m].copy() for m in masks]
        if any(len(b)==0 for b in [train,sel,bank,cal,test]):raise ValueError('Empty date block')
        print('rows',[len(b) for b in [train,sel,bank,cal,test]],flush=True)
        pred={};chosen={};models={};calibrators={};inc_means={p:s.all_projections(frame) for p,s in suites.items()}
        basic=families['basic']; learned=['pred_minutes']
        configs={'expanding':(basic,'expanding'),'rolling':(basic,'rolling'),
                 'decay_90':(basic,'decay_90'),'decay_365':(basic,'decay_365'),
                 'season_2':(basic,'season_2'),'season_4':(basic,'season_4'),
                 'minutes':(basic+learned,'expanding'),
                 'pace':(basic+families['pace'],'expanding'),
                 'defense':(basic+families['defense'],'expanding'),
                 'pace_defense':(basic+families['pace']+families['defense'],'expanding'),
                 'role_usage':(basic+families['role'],'expanding'),
                 'tracking':(basic+families['tracking'],'expanding'),
                 'lineup':(basic+families['lineup'],'expanding'),
                 'matchup':(basic+families['matchup'],'expanding'),
                 'pace_matchup':(basic+families['pace']+families['matchup'],'expanding'),
                 'defense_matchup':(basic+families['defense']+families['matchup'],'expanding'),
                 'blowout':(basic+['pred_blowout','pred_game_margin'],'expanding'),
                 'full':(basic+families['pace']+families['defense']+families['role']+families['tracking']+
                         families['matchup']+families['lineup']+learned+['pred_usage_percentage','pred_possessions','pred_blowout','pred_game_margin'],'expanding')}
        for target in target_order:
            print(' ',target,flush=True);candidates={};scores={}
            for name,(cols,strategy) in configs.items():
                cols=list(dict.fromkeys(cols))
                # No evidence in fitting block => report unavailable, do not fake an ablation.
                additions=[c for c in cols if c not in basic]
                if additions and not train[additions].notna().any().any():
                    selection.append(dict(fold=fold.name,target=target,candidate=name,status='NOT_READY',reason='No fitting coverage'))
                    continue
                model=fit(train,'target_'+target,cols,strategy,fold.train_end)
                values=np.maximum(0,predict(model,frame,cols));candidates[name]=values
                metric=continuous(sel['target_'+target],values[masks[1]])
                scores[name]=metric['mae'];models[(target,name)]=(model,cols)
                selection.append(dict(fold=fold.name,target=target,candidate=name,status='EXPERIMENTAL',features=cols,**metric,
                    test_mae=continuous(test['target_'+target],values[masks[4]])['mae']))
            chain='chain_'+target
            if chain in frame:
                candidates['structural_chain']=frame[chain].to_numpy()
                scores['structural_chain']=continuous(sel['target_'+target],frame.loc[masks[1],chain])['mae']
                selection.append(dict(fold=fold.name,target=target,candidate='structural_chain',status='EXPERIMENTAL',mae=scores['structural_chain'],
                    test_mae=continuous(test['target_'+target],frame.loc[masks[4],chain])['mae'],features=['chronological predicted minutes/usage/possessions/attempts/efficiencies']))
            chosen[target]=min(scores,key=scores.get);pred[target]=candidates[chosen[target]]
        # Coherent makes/attempts bounds and component sums; same rules for all blocks.
        pred['fg3a']=np.minimum(pred['fg3a'],pred['fga']);pred['fgm']=np.minimum(pred['fgm'],pred['fga'])
        pred['threes']=np.minimum(pred['threes'],np.minimum(pred['fg3a'],pred['fgm']));pred['ftm']=np.minimum(pred['ftm'],pred['fta'])
        for target,parts in COMBOS.items():pred[target]=sum(pred[p] for p in parts);chosen[target]='sum_of_components'
        for target in TARGETS+list(COMBOS):
            s=suites[paths[target]];means=inc_means[paths[target]];lines=s.lines[target]
            v=pred[target];actual=frame['target_'+target].to_numpy()
            calibration=ResidualCalibration().fit(actual[masks[2]],v[masks[2]],actual[masks[3]],v[masks[3]],lines)
            calibrators[target]=calibration
            inc=means[target][masks[4]]
            sliced={t:a[masks[4]] for t,a in means.items()}
            incp=s.calibrators[target].predict(s.raw_cdf(sliced,test,target,lines,s.methods[target]).ravel()).reshape(len(test),-1)
            im=continuous(actual[masks[4]],inc);cm=continuous(actual[masks[4]],v[masks[4]])
            ip=probability_metrics(actual[masks[4]][:,None]<=lines,incp);cp=calibration.report(actual[masks[4]],v[masks[4]])
            parts=COMBOS.get(target,[target]);feature_list=[]
            for part in parts:
                pick=chosen[part]
                feature_list+=models[(part,pick)][1] if (part,pick) in models else ['structural_chain']
            results.append(dict(fold=fold.name,target=target,incumbent_version=s.version,challenger=chosen[target],
                components={p:chosen[p] for p in parts},features=sorted(set(feature_list)),rows=len(test),dates=int(test.game_date.nunique()),
                incumbent=im,challenger_metrics=cm,incumbent_probability=ip,challenger_probability=cp,
                mae_delta=cm['mae']-im['mae'],brier_delta=cp['brier']-ip['brier'],
                status='EXPERIMENTAL',promote=False,reason='Short retrospective test blocks; no automatic promotion; require prospective evidence'))
            out=test[['player_id','game_id','game_date','season','team_id','opponent_team_id','is_home','minutes_last20','minutes_cv','pace_context','pred_blowout']].copy()
            out['fold']=fold.name;out['target']=target;out['actual']=actual[masks[4]];out['incumbent']=inc;out['challenger']=v[masks[4]]
            out['selected']=chosen[target];all_predictions.append(out)
        # Star/role associations are descriptive; predicted risk is tested in minutes ablation above.
        margin=history.drop_duplicates('game_id').set_index('game_id')
        for label,ix in [('high_minutes',test.minutes_last20>=30),('rotation',test.minutes_last20.between(18,30,inclusive='left')),
                         ('low_minutes',test.minutes_last20<18),('high_usage',test.usage_percentage_last20>=.25)]:
            a=test.loc[ix].copy();actual_margin=a.game_id.map(margin.home_team_score-margin.visitor_team_score).abs()
            for blow in [False,True]:
                group=a[(actual_margin>=gr['threshold'])==blow]
                role_reports.append(dict(fold=fold.name,role=label,actual_blowout=blow,n=len(group),
                    mean_minutes=float(group.target_minutes.mean()) if len(group) else None,
                    mean_change_from_prior20=float((group.target_minutes-group.minutes_last20).mean()) if len(group) else None,
                    interpretation='Association, not causal adjustment; no verified historical starter classification'))
        game_reports[fold.name]['v3_common_points']=v3_comparison(config,v3,test,pred['points'][masks[4]],inc_means[paths['points']]['points'][masks[4]])
        artifact=dict(fold=asdict(fold),chosen=chosen,models=models,upstream=components,game=gm,calibrators=calibrators,
                      families=families,status='EXPERIMENTAL',production_compatible=False)
        joblib.dump(artifact,output/(fold.name+'.joblib'))
        manifest[fold.name]=dict(boundaries=asdict(fold),blocks={name:dict(rows=len(b),start=str(b.game_date.min().date()),end=str(b.game_date.max().date()))
            for name,b in zip(['fit','selection','residual_bank','calibration','test'],[train,sel,bank,cal,test])},chosen=chosen)
        dump(output/'results.json',results);dump(output/'selection.json',selection);dump(output/'game_results.json',game_reports)
    pd.concat(all_predictions).to_csv(output/'holdout_predictions.csv',index=False)
    pd.DataFrame(role_reports).to_csv(output/'role_minutes.csv',index=False)
    teammate_study(history,'2026-11-09').to_csv(output/'teammate_associations.csv',index=False)
    lineup_path=Path(raw_directory)/'lineup_stats.json'
    if lineup_path.exists():
        lineup_profiles(json.loads(lineup_path.read_text()).get('rows',[]),dict(zip(history.game_id,history.game_date))).to_csv(output/'lineup_profiles.csv',index=False)
    dump(output/'chronology.json',ledgers);dump(output/'manifest.json',manifest)
    assert before==registry(config),'Production registry changed during research'
    dump(output/'registry_preservation.json',dict(unchanged=True,registries=before))
    dump(output/'artifact_hashes.json',{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in output.glob('*.joblib')})
    print('COMPLETE',output,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output');p.add_argument('--raw-directory',default='data/research/v1_1_backfill')
    args=p.parse_args();version='v1_1_'+utc_now().replace(':','').replace('-','').split('.')[0]
    run(load_config(),Path(args.output or 'models/research/'+version),args.raw_directory)


if __name__=='__main__':main()
