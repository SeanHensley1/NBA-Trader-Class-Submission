"""Date-isolated model selection, empirical joint residuals and held-out CDF calibration."""
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from scipy.stats import poisson
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score,brier_score_loss,log_loss
from threadpoolctl import threadpool_limits
from .config import utc_now,registry_path,resolve_prop_artifact,legacy_v3_dataset
from .storage import connect,json_text
from .prop_features import CORE,SUPPORT,COMBOS,ADVANCED,build_features,load_history

TARGETS=CORE+SUPPORT


def continuous(actual,predicted):
    return {'mae':float(mean_absolute_error(actual,predicted)),
            'rmse':float(mean_squared_error(actual,predicted)**.5),'r2':float(r2_score(actual,predicted))}


def probability_metrics(y,p):
    y=np.asarray(y).ravel(); p=np.clip(np.asarray(p).ravel(),1e-6,1-1e-6)
    buckets=[]
    for low in np.arange(0,1,.1):
        ix=(p>=low)&(p<low+.1)
        if ix.any(): buckets.append({'lower':round(float(low),2),'n':int(ix.sum()),'predicted':float(p[ix].mean()),'actual':float(y[ix].mean())})
    return dict(brier=float(brier_score_loss(y,p)),log_loss=float(log_loss(y,p,labels=[0,1])),
                accuracy=float(((p>=.5)==y).mean()),ece=float(sum(b['n']*abs(b['predicted']-b['actual']) for b in buckets)/len(y)),buckets=buckets)


class PropSuite:
    def __init__(self):
        self.models={}; self.chosen={}; self.columns=[]; self.residuals=None
        self.calibrators={}; self.methods={}; self.metadata={}; self.lines={}; self.version=None

    def _predict_target(self,frame,target,kind):
        if kind.startswith('last') or kind=='season':
            col=f'{target}_{kind}'
            return frame[col].fillna(frame[f'{target}_last20']).to_numpy()
        model,columns=self.models[(target,kind)]
        with threadpool_limits(limits=2): values=model.predict(frame[columns])
        if kind=='structural': values=values*self.project(frame,'minutes')
        return np.maximum(0,values)

    def project(self,frame,target):
        if target in COMBOS: return sum(self.project(frame,t) for t in COMBOS[target])
        return self._predict_target(frame,target,self.chosen[target])

    def all_projections(self,frame):
        values={t:self.project(frame,t) for t in TARGETS}
        # Coherent makes/attempts bounds apply equally in validation and inference.
        values['fgm']=np.minimum(values['fgm'],values['fga'])
        values['threes']=np.minimum(values['threes'],np.minimum(values['fgm'],values['fg3a']))
        values['ftm']=np.minimum(values['ftm'],values['fta'])
        for t,parts in COMBOS.items(): values[t]=sum(values[p] for p in parts)
        return values

    def samples(self,means,index,target,minutes,method=None):
        bank=self.residuals
        if (method or self.methods.get(target))=='conditional':
            mask=(self.bank_minutes>=30) if minutes>=30 else (self.bank_minutes<30)
            if mask.sum()>=200: bank=bank[mask]
        # Sample aligned residual vectors: cross-stat dependence is preserved.
        components=COMBOS.get(target,[target])
        return sum(np.maximum(0,np.rint(means[t][index]+bank[:,TARGETS.index(t)])) for t in components)

    def raw_cdf(self,means,frame,target,thresholds,method):
        if method=='poisson': return poisson.cdf(np.floor(thresholds)[None,:],means[target][:,None])
        result=[]
        for i,m in enumerate(means['minutes']):
            samples=np.sort(self.samples(means,i,target,m,method))
            result.append(np.searchsorted(samples,np.floor(thresholds),side='right')/len(samples))
        return np.array(result)

    def probabilities(self,means,frame,target,line):
        # Counts: integer lines have nonzero push mass; half-lines do not.
        lo=np.ceil(line)-1; hi=np.floor(line)
        raw=self.raw_cdf(means,frame,target,np.array([lo,hi]),self.methods[target])[0]
        cdf=np.clip(self.calibrators[target].predict(raw),0,1)
        if lo<0: cdf[0]=0
        if hi<0: cdf[1]=0
        under=float(cdf[0]); over=float(1-cdf[1]); push=float(max(0,cdf[1]-cdf[0]))
        return {'over':over,'under':under,'push':push}


def fit_regressor(config,x,y,weights=None):
    settings=config['training']
    model=HistGradientBoostingRegressor(max_iter=settings['max_iter'],learning_rate=settings['learning_rate'],
            max_leaf_nodes=settings['max_leaf_nodes'],min_samples_leaf=settings['min_samples_leaf'],
            l2_regularization=2,early_stopping=False,random_state=42)
    with threadpool_limits(limits=2): model.fit(x,y,sample_weight=weights)
    return model


def train_suite(config,version=None):
    history=load_history(config); data,columns=build_features(history,config)
    data=data.dropna(subset=['target_'+t for t in TARGETS]).sort_values(['game_date','player_id']).reset_index(drop=True)
    dates=np.sort(data.game_date.unique())
    if len(dates)<100: raise ValueError('Need at least 100 distinct game dates')
    boundaries=[dates[int(len(dates)*q)] for q in [.55,.70,.775,.85]]
    blocks=[data[data.game_date<boundaries[0]]]
    for a,b in zip(boundaries,boundaries[1:]): blocks.append(data[(data.game_date>=a)&(data.game_date<b)])
    blocks.append(data[data.game_date>=boundaries[-1]])
    train,select,bank,calibrate,test=blocks
    for a,b in zip(blocks,blocks[1:]): assert a.game_date.max()<b.game_date.min()
    suite=PropSuite();suite.columns=columns;suite.version=version or 'props_'+utc_now().replace(':','').replace('-','').split('.')[0]
    basic=[c for c in columns if not any(c.startswith(a+'_') for a in ADVANCED) and c!='usage_trend']
    no_context=[c for c in basic if not c.startswith(('team_','opponent_','pace_','expected_margin'))]
    ages=(train.game_date.max()-train.game_date).dt.days.to_numpy()
    weights=2**(-ages/config['training']['recency_half_life_days'])
    report={'version':suite.version,'splits':{name:{'rows':len(b),'start':str(b.game_date.min().date()),'end':str(b.game_date.max().date())}
            for name,b in zip(['train','selection','residual_bank','calibration','test'],blocks)},'targets':{},'ablation':[],
            'notes':['Probabilities conditional on participation. No historical injury/lineup adjustments.',
                     'Final test is untouched by fitting, model selection, residual estimation or isotonic calibration.',
                     'No automatic replacement of V3. Fixed historical validation does not guarantee current-season accuracy.']}
    # Minutes precede per-minute rate models. Rates never use target-game minutes as a prediction feature.
    for target in ['minutes']+[t for t in TARGETS if t!='minutes']:
        print('Training',target,flush=True)
        y=train['target_'+target]
        scores={}
        for name in ['last5','last10','last20','season']:
            scores[name]=continuous(select['target_'+target],suite._predict_target(select,target,name))
        for kind,cols,w in [('direct',basic,None),('recency',basic,weights),('advanced',columns,None),('no_context',no_context,None)]:
            model=fit_regressor(config,train[cols],y,w); suite.models[(target,kind)]=(model,cols)
            pred=suite._predict_target(select,target,kind); scores[kind]=continuous(select['target_'+target],pred)
            report['ablation'].append(dict(target=target,family=kind,rows=len(select),**scores[kind]))
        if target!='minutes':
            rate=y/train.target_minutes.clip(lower=1)
            model=fit_regressor(config,train[basic],rate,train.target_minutes)
            suite.models[(target,'structural')]=(model,basic)
            scores['structural']=continuous(select['target_'+target],suite._predict_target(select,target,'structural'))
        suite.chosen[target]=min(scores,key=lambda k:scores[k]['mae'])
        report['targets'][target]={'selection':scores,'chosen':suite.chosen[target]}
    bank_means=suite.all_projections(bank)
    suite.residuals=np.column_stack([bank['target_'+t]-bank_means[t] for t in TARGETS])
    suite.bank_minutes=bank_means['minutes']
    means_cal=suite.all_projections(calibrate); means_test=suite.all_projections(test)
    # Choose distribution method on first calibration dates; fit isotonic on later dates.
    cal_dates=np.sort(calibrate.game_date.unique()); middle=cal_dates[len(cal_dates)//2]
    choose_mask=(calibrate.game_date<middle).to_numpy(); fit_mask=~choose_mask
    report['distribution_selection_end']=str(pd.Timestamp(middle).date())
    predictions=test[['player_id','game_id','game_date','season','is_home','minutes_last20','minutes_cv','pace_context','opponent_margin_last10','rest_days']].copy()
    validation=config['validation']
    for target in TARGETS+list(COMBOS):
        if target not in report['targets']: report['targets'][target]={'chosen':'sum_of_components'}
        entry=report['targets'][target]
        if target in COMBOS:
            actual_train=sum(train['target_'+t] for t in COMBOS[target])
        else: actual_train=train['target_'+target]
        lines=np.unique(np.floor(np.quantile(actual_train,[.1,.25,.4,.5,.6,.75,.9]))+.5)
        suite.lines[target]=lines
        actual_cal=calibrate['target_'+target].to_numpy();actual_test=test['target_'+target].to_numpy()
        observed=(actual_cal[:,None]<=lines[None,:]).astype(int)
        candidates=['global','conditional']+(['poisson'] if target in CORE else [])
        raw={m:suite.raw_cdf(means_cal,calibrate,target,lines,m) for m in candidates}
        metrics={m:probability_metrics(observed[choose_mask],p[choose_mask]) for m,p in raw.items()}
        method=min(metrics,key=lambda m:metrics[m]['brier']);suite.methods[target]=method
        iso=IsotonicRegression(y_min=0,y_max=1,out_of_bounds='clip')
        iso.fit(raw[method][fit_mask].ravel(),observed[fit_mask].ravel());suite.calibrators[target]=iso
        p_test=iso.predict(suite.raw_cdf(means_test,test,target,lines,method).ravel()).reshape(len(test),-1)
        expected=(actual_test[:,None]<=lines[None,:]).astype(int)
        # Prior calibrated marginal baseline uses the same earlier calibration dates.
        prior=observed[fit_mask].mean(axis=0); prior_matrix=np.tile(prior,(len(test),1))
        prob=probability_metrics(expected,p_test); base_prob=probability_metrics(expected,prior_matrix)
        parts=COMBOS.get(target,[target])
        baselines={h:continuous(actual_test,sum(test[f'{t}_{h}'].fillna(test[f'{t}_last20']) for t in parts)) for h in ['last5','last10','last20','season']}
        result=continuous(actual_test,means_test[target]);best_baseline=min(v['mae'] for v in baselines.values())
        gates={'test_sample':len(test)>=validation['min_test_rows'],
               'calibration_sample':int(fit_mask.sum())>=validation['min_calibration_rows'],
               'mae_vs_baseline':result['mae']<=best_baseline*validation['max_mae_ratio'],
               'brier_vs_prior':prob['brier']<base_prob['brier'],
               'calibration_ece':prob['ece']<=validation['max_ece']}
        status='VALIDATED' if all(gates.values()) else 'EXPERIMENTAL'
        entry.update(status=status,gates=gates,continuous=result,baselines=baselines,probability=prob,
                     probability_baseline=base_prob,distribution_candidates=metrics,distribution=method,
                     tested_lines=lines.tolist(),test_rows=len(test),calibration_rows=int(fit_mask.sum()))
        strata={}
        labels={'role':np.where(test.minutes_last20>=30,'30+ recent minutes',np.where(test.minutes_last20>=18,'18–30 recent minutes','under 18 recent minutes')),
                'home':test.is_home.astype(str),'season':test.season.astype(str),
                'minutes_stability':np.where(test.minutes_cv<=.2,'CV <= .2','CV > .2'),
                'pace':np.where(test.pace_context>=100,'100+','below 100 / missing'),
                'rest':np.where(test.rest_days==0,'back-to-back','rested'),
                'opponent_strength':np.where(test.opponent_margin_last10>=0,'positive margin','negative / missing')}
        for label,values in labels.items():
            strata[label]={}
            for value in np.unique(values):
                mask=np.asarray(values)==value
                if mask.sum()<20: continue
                strata[label][str(value)]={'n':int(mask.sum()),**continuous(actual_test[mask],means_test[target][mask]),
                                          'brier':probability_metrics(expected[mask],p_test[mask])['brier']}
        entry['strata']=strata
        predictions['actual_'+target]=actual_test;predictions['projected_'+target]=means_test[target]
    # Honest incumbent comparison only after the original script's training cutoff.
    original=pd.read_csv(legacy_v3_dataset()).sort_values('game_date')
    cutoff=original.iloc[int(len(original)*.8)-1].game_date
    common=original[original.game_date>cutoff].merge(predictions[['player_id','game_date','actual_points','projected_points']].assign(
        game_date=lambda x:x.game_date.dt.strftime('%Y-%m-%d')),on=['player_id','game_date'])
    if not common.empty:
        incumbent=joblib.load(config['model_path'])
        with threadpool_limits(limits=2): direct=incumbent.predict(common[list(incumbent.feature_names_in_)])
        report['incumbent_comparison']={'rows':len(common),'original_training_cutoff':cutoff,
          'v3':continuous(common.actual_points,direct),'challenger':continuous(common.actual_points,common.projected_points)}
        disagreement=np.abs(direct-common.projected_points.to_numpy()); errors=np.abs(common.actual_points-common.projected_points)
        report['incumbent_comparison']['disagreement_error_correlation']=float(np.corrcoef(disagreement,errors)[0,1])
        report['incumbent_comparison']['interpretation']='Observed association only; no confidence bonus or penalty is applied.'
    suite.metadata=report
    directory=Path(config['model_directory'])/suite.version;directory.mkdir(parents=True,exist_ok=False)
    artifact=directory/'suite.joblib';joblib.dump(suite,artifact)
    (directory/'validation.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    pd.DataFrame(report['ablation']).to_csv(directory/'ablation.csv',index=False)
    predictions.to_csv(directory/'holdout_predictions.csv',index=False)
    fingerprint=hashlib.sha256(artifact.read_bytes()).hexdigest()
    with connect(config['database']) as c:
        for target,entry in report['targets'].items():
            exists=c.execute('SELECT 1 FROM prop_model_registry WHERE target=? AND active=1',(target,)).fetchone()
            c.execute('INSERT INTO prop_model_registry VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (suite.version,target,entry['status'],utc_now(),report['splits']['train']['start'],report['splits']['train']['end'],
                       report['splits']['test']['start'],report['splits']['test']['end'],json_text(columns),json_text(entry),registry_path(artifact),fingerprint,int(not exists)))
    print('Saved',artifact,flush=True)
    return report


def load_suite(config,target):
    with connect(config['database'],readonly=True) as c:
        row=c.execute('SELECT * FROM prop_model_registry WHERE target=? AND active=1',(target,)).fetchone()
    if row is None: return None,None
    if row['status'] in ('NOT_READY','DISABLED'): return None,dict(row)
    artifact=resolve_prop_artifact(config,row)
    if hashlib.sha256(artifact.read_bytes()).hexdigest()!=row['artifact_sha256']: raise ValueError('Prop model fingerprint mismatch')
    return joblib.load(artifact),dict(row)
