"""Chronological research estimators and calibration; no registry mutations."""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from threadpoolctl import threadpool_limits
from nba_platform.prop_models import continuous, probability_metrics


@dataclass(frozen=True)
class Fold:
    name: str
    train_end: str
    selection_end: str
    bank_end: str
    calibration_end: str
    test_end: str

    def masks(self, dates):
        dates=pd.to_datetime(dates)
        ends=[pd.Timestamp(x) for x in [self.train_end,self.selection_end,self.bank_end,self.calibration_end,self.test_end]]
        if not all(a<b for a,b in zip(ends,ends[1:])):raise ValueError('Fold boundaries must increase')
        return [dates<=ends[0]]+[(dates>a)&(dates<=b) for a,b in zip(ends,ends[1:])]


FOLDS=[Fold('historical','2026-04-15','2026-04-30','2026-05-07','2026-05-15','2026-06-13'),
       Fold('current','2026-10-26','2026-11-02','2026-11-05','2026-11-08','2026-11-11')]


def weights(frame, strategy, cutoff):
    age=(pd.Timestamp(cutoff)-frame.game_date).dt.days.to_numpy()
    if (age<0).any():raise ValueError('Future rows in fitting data')
    if strategy.startswith('decay_'):return 2.**(-age/int(strategy.split('_')[1]))
    if strategy.startswith('season_'):
        return np.where(frame.season==frame.season.max(),float(strategy.split('_')[1]),1.)
    return np.ones(len(frame))


def fit(frame, target, cols, strategy='expanding', cutoff=None, classifier=False):
    cutoff=pd.Timestamp(cutoff or frame.game_date.max())
    train=frame[frame.game_date<=cutoff]
    if strategy=='rolling':train=train[train.game_date>cutoff-pd.Timedelta(days=730)]
    train=train[train[target].notna()]
    if len(train)<30:raise ValueError('Insufficient training rows')
    cls=HistGradientBoostingClassifier if classifier else HistGradientBoostingRegressor
    model=cls(max_iter=60,max_leaf_nodes=15,min_samples_leaf=35,l2_regularization=5,
              learning_rate=.08,early_stopping=False,random_state=42)
    with threadpool_limits(limits=2):model.fit(train[cols],train[target],sample_weight=weights(train,strategy,cutoff))
    return model


def predict(model, frame, cols, classifier=False):
    with threadpool_limits(limits=2):
        if classifier:
            p=model.predict_proba(frame[cols])
            return p[:,list(model.classes_).index(1)] if 1 in model.classes_ else np.zeros(len(frame))
        return model.predict(frame[cols])


def crossfit(frame, target, cols, fold, classifier=False):
    """Out-of-time training inputs; a final frozen refit supplies all later blocks."""
    out=np.full(len(frame),np.nan);train=frame[frame.game_date<=pd.Timestamp(fold.train_end)]
    first=train.game_date.min()+pd.Timedelta(days=180)
    boundaries=list(pd.date_range(first,pd.Timestamp(fold.train_end),freq='180D'))+[pd.Timestamp(fold.train_end)+pd.Timedelta(days=1)]
    ledger=[]
    for start,end in zip(boundaries,boundaries[1:]):
        fitting=train[train.game_date<start];ix=(frame.game_date>=start)&(frame.game_date<end)
        if len(fitting)<100 or not ix.any():continue
        model=fit(fitting,target,cols,classifier=classifier)
        out[ix]=predict(model,frame.loc[ix],cols,classifier)
        ledger.append(dict(target=target,fit_end=str(fitting.game_date.max().date()),predict_start=str(start.date()),predict_end=str((end-pd.Timedelta(days=1)).date())))
    model=fit(train,target,cols,classifier=classifier)
    later=frame.game_date>pd.Timestamp(fold.train_end)
    if later.any():out[later]=predict(model,frame.loc[later],cols,classifier)
    ledger.append(dict(target=target,fit_end=fold.train_end,predict_start=str((pd.Timestamp(fold.train_end)+pd.Timedelta(days=1)).date()),predict_end=fold.test_end))
    return out,model,ledger


def game_predictions(g, cols, fold):
    """Empirical threshold is selected from fitting margins, never test outcomes."""
    g=g[g.game_date<=pd.Timestamp(fold.test_end)].copy()
    train=g[g.game_date<=pd.Timestamp(fold.train_end)]
    threshold=float(np.quantile(abs(train.margin),.75))
    # Crossfit threshold also comes only from each fitting prefix.
    margin,margin_model,ledger=crossfit(g,'margin',cols,fold)
    prob=np.full(len(g),np.nan)
    starts=list(pd.date_range(g.game_date.min()+pd.Timedelta(days=180),pd.Timestamp(fold.train_end),freq='180D'))
    ends=starts[1:]+[pd.Timestamp(fold.train_end)+pd.Timedelta(days=1)]
    for start,end in zip(starts,ends):
        fitting=g[g.game_date<start].copy();ix=(g.game_date>=start)&(g.game_date<end)
        if len(fitting)<100 or not ix.any():continue
        cut=float(np.quantile(abs(fitting.margin),.75));fitting['blowout']=(abs(fitting.margin)>=cut).astype(int)
        model=fit(fitting,'blowout',cols,classifier=True);prob[ix]=predict(model,g.loc[ix],cols,True)
    g['blowout']=(abs(g.margin)>=threshold).astype(int)
    model=fit(g[g.game_date<=pd.Timestamp(fold.train_end)],'blowout',cols,classifier=True)
    later=g.game_date>pd.Timestamp(fold.train_end);prob[later]=predict(model,g.loc[later],cols,True)
    win=g.copy();win['home_win']=(win.margin>0).astype(int)
    win_model=fit(win[win.game_date<=pd.Timestamp(fold.train_end)],'home_win',cols,classifier=True)
    win_prob=predict(win_model,g,cols,True)
    masks=fold.masks(g.game_date);cal=masks[3];test=masks[4]
    iso=IsotonicRegression(out_of_bounds='clip').fit(prob[cal],g.loc[cal,'blowout'])
    wi=IsotonicRegression(out_of_bounds='clip').fit(win_prob[cal],win.loc[cal,'home_win'])
    report=dict(threshold=threshold,threshold_rule='75th percentile of absolute fitting margins',
        test_games=int(test.sum()),margin=continuous(g.loc[test,'margin'],margin[test]),
        blowout=probability_metrics(g.loc[test,'blowout'],iso.predict(prob[test])),
        win=probability_metrics(win.loc[test,'home_win'],wi.predict(win_prob[test])),
        blowout_prior_brier=float(np.mean((g.loc[test,'blowout']-g.loc[masks[0],'blowout'].mean())**2)),
        margin_baseline_mae=float(np.mean(abs(g.loc[test,'margin']-(g.loc[test,'home_margin_10']-g.loc[test,'away_margin_10'])))))
    # Raw classifier probabilities are the chronological feature; calibrated test probability is reporting only.
    g['pred_game_margin']=margin;g['pred_blowout']=prob
    artifacts=dict(margin=margin_model,blowout=model,win=win_model,blowout_calibrator=iso,win_calibrator=wi,columns=cols,threshold=threshold)
    return g,report,artifacts,ledger


class ResidualCalibration:
    def fit(self, bank_y, bank_mean, cal_y, cal_mean, lines):
        self.residuals=np.asarray(bank_y)-np.asarray(bank_mean);self.lines=np.asarray(lines)
        raw=self.cdf(cal_mean,self.lines)
        self.iso=IsotonicRegression(y_min=0,y_max=1,out_of_bounds='clip')
        self.iso.fit(raw.ravel(),(np.asarray(cal_y)[:,None]<=self.lines).ravel())
        return self

    def cdf(self, mean, lines):
        samples=np.maximum(0,np.rint(np.asarray(mean)[:,None]+self.residuals[None,:]))
        return np.column_stack([(samples<=np.floor(line)).mean(axis=1) for line in lines])

    def probabilities(self, mean, line):
        c=self.iso.predict(self.cdf([mean],[np.ceil(line)-1,np.floor(line)]).ravel())
        if np.ceil(line)-1<0:c[0]=0
        return dict(under=float(c[0]),over=float(1-c[1]),push=float(max(0,c[1]-c[0])))

    def report(self, actual, means):
        p=self.iso.predict(self.cdf(means,self.lines).ravel()).reshape(len(means),-1)
        metrics=probability_metrics(np.asarray(actual)[:,None]<=self.lines,p)
        low,high=np.quantile(self.residuals,[.1,.9]);actual=np.asarray(actual)
        metrics['interval_80_coverage']=float(((actual>=np.maximum(0,means+low))&(actual<=means+high)).mean())
        return metrics
