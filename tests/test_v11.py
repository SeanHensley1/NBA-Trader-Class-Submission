import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from nba_platform.config import load_config, ROOT
from nba_platform.research.features import prior_join, build_research_features
from nba_platform.prop_features import BASIC, ADVANCED
from nba_platform.research.models import Fold, FOLDS, weights, crossfit, ResidualCalibration, game_predictions
from nba_platform.research.contexts import shrunk_effect, evaluate_prop_with_defender_scenario, lineup_profiles
from nba_platform.research.monitoring import settle, monitoring_report, outcome


class ChronologyTests(unittest.TestCase):
    def test_separate_context_features_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'raw.db'
            with sqlite3.connect(db) as c:c.execute('CREATE TABLE raw_stat_records(family TEXT,payload_json TEXT)')
            rows=[]
            for i,date in enumerate(pd.date_range('2026-01-01',periods=50)):
                for player in [1,2]:
                    r={k:1. for k in BASIC+ADVANCED}
                    r.update(player_id=player,game_id=i,game_date=date,season=2025,team_id=player,
                        opponent_team_id=3-player,is_home=int(player==1),postseason=0,minutes=30,points=20,
                        home_team_score=20,visitor_team_score=20)
                    rows.append(r)
            h=pd.DataFrame(rows);cfg=load_config();cfg['database']=str(db)
            a,families,_,_=build_research_features(h,cfg,tmp)
            changed=h.copy();cut=pd.Timestamp('2026-02-10')
            changed.loc[changed.game_date>=cut,['fga','points','assists','turnovers','pace']]=999
            b,_,_,_=build_research_features(changed,cfg,tmp)
            cols=list(dict.fromkeys(c for family in families.values() for c in family))
            pd.testing.assert_frame_equal(a.loc[a.game_date<=cut,cols],b.loc[b.game_date<=cut,cols])
            self.assertTrue(set(families['pace']).isdisjoint(families['defense']))
            for target in ['fga','assists','turnovers']:
                self.assertIn('def_allowed_'+target+'_10',families['defense'])
            self.assertFalse(any(c.startswith('target_') for c in cols))

    def test_fold_dates_disjoint(self):
        for fold in FOLDS:
            d=pd.Series(pd.date_range('2023-01-01',fold.test_end))
            masks=fold.masks(d)
            self.assertTrue((sum(m.astype(int) for m in masks)==1).all())
            for a,b in zip(masks,masks[1:]):self.assertLess(d[a].max(),d[b].min())

    def test_same_day_context_excluded(self):
        right=pd.DataFrame(dict(player_id=[1,1],game_date=pd.to_datetime(['2026-01-01','2026-01-02']),value=[5,999]))
        left=right[['player_id','game_date']].copy()
        got=prior_join(left,right,'player_id',['value'])
        self.assertTrue(pd.isna(got.value.iloc[0]));self.assertEqual(got.value.iloc[1],5)

    def test_weights_and_future_rejection(self):
        f=pd.DataFrame(dict(game_date=pd.to_datetime(['2025-01-01','2026-01-01']),season=[2024,2025]))
        np.testing.assert_allclose(weights(f,'decay_365','2026-01-01'),[.5,1])
        np.testing.assert_allclose(weights(f,'season_4','2026-01-01'),[1,4])
        with self.assertRaises(ValueError):weights(f,'expanding','2025-01-01')

    def test_crossfit_no_future_outcomes(self):
        d=pd.date_range('2023-01-01',periods=600)
        f=pd.DataFrame(dict(game_date=d,season=2023,x=np.sin(np.arange(600)),y=np.arange(600)%7))
        fold=Fold('fixture',str(d[499].date()),str(d[524].date()),str(d[549].date()),str(d[574].date()),str(d[599].date()))
        a,_,ledger=crossfit(f,'y',['x'],fold)
        changed=f.copy();changed.loc[changed.game_date>=d[500],'y']=99999
        b,_,_=crossfit(changed,'y',['x'],fold)
        np.testing.assert_allclose(a,b,equal_nan=True)
        for item in ledger:self.assertLess(item['fit_end'],item['predict_start'])

    def test_calibration_push_and_normalization(self):
        c=ResidualCalibration().fit([0,1,2,3,4],[2]*5,[0,1,2,3,4]*3,[2]*15,[.5,1.5,2.5,3.5])
        for line in [0,.5,2,2.5,20]:
            p=c.probabilities(2,line)
            self.assertAlmostEqual(sum(p.values()),1)
            self.assertTrue(all(0<=x<=1 for x in p.values()))
            if line%1:self.assertEqual(p['push'],0)

    def test_game_probabilities_and_minutes_feature(self):
        d=pd.date_range('2023-01-01',periods=600);x=np.sin(np.arange(600)/7)
        g=pd.DataFrame(dict(game_id=np.arange(600),game_date=d,season=2023,margin=np.round(20*x),home_margin_10=x,away_margin_10=-x))
        fold=Fold('fixture',str(d[499].date()),str(d[524].date()),str(d[549].date()),str(d[574].date()),str(d[599].date()))
        got,r,_,_=game_predictions(g,['home_margin_10','away_margin_10'],fold)
        self.assertEqual(r['threshold'],float(np.quantile(abs(g.margin[:500]),.75)))
        self.assertTrue(got.pred_blowout.dropna().between(0,1).all())
        self.assertTrue(got.pred_blowout.iloc[500:].notna().all())


class ContextTests(unittest.TestCase):
    def test_teammate_shrinkage(self):
        self.assertEqual(shrunk_effect([10]*3,[20]*3)['effect'],0)
        small=shrunk_effect([10]*10,[20]*10);large=shrunk_effect([10]*100,[20]*100)
        self.assertGreater(large['effect'],small['effect']);self.assertLess(large['effect'],10)

    def test_defender_scenario_hierarchy_and_future_exclusion(self):
        h=pd.DataFrame(dict(game_id=range(20),game_date=pd.date_range('2025-01-01',periods=20),player_id=1,team_id=10,minutes=35,points=20))
        rows=[dict(game_id=i,player_id=1,opponent_player_id=2,stats=dict(matchup_seconds=180,player_points=3)) for i in range(20)]
        args=dict(history=h,matchups=rows,baseline_projection=20)
        low=evaluate_prop_with_defender_scenario(1,'points',20.5,2,as_of='2025-01-04',**args)
        high=evaluate_prop_with_defender_scenario(1,'points',20.5,2,as_of='2025-02-01',**args)
        self.assertEqual(low['fallback'],'PLAYER_BASELINE');self.assertEqual(high['fallback'],'PLAYER_VS_DEFENDER')
        self.assertEqual(high['assignment'],'USER_ASSUMED');self.assertFalse(high['numerical_adjustment_applied'])
        self.assertLess(high['shrinkage_weight'],1);self.assertIsNone(high['over_probability'])
        role=evaluate_prop_with_defender_scenario(3,'points',20.5,2,as_of='2025-02-01',
            history=pd.concat([h,h.assign(player_id=3)]),matchups=rows,baseline_projection=20)
        self.assertEqual(role['fallback'],'DEFENDER_VS_SIMILAR_ROLE')
        team=evaluate_prop_with_defender_scenario(3,'points',20.5,99,as_of='2025-02-01',opponent_team_id=20,
            history=pd.concat([h,h.assign(player_id=3),h.assign(player_id=2,team_id=20)]),matchups=rows,baseline_projection=20)
        self.assertEqual(team['fallback'],'OPPONENT_TEAM_PROFILE')

    def test_lineup_profiles_not_stints(self):
        rows=[dict(game_id=1,team_id=2,player_ids=[1,2,3,4,5],stats={'min':10,'poss':20,'net_rating':5})]
        p=lineup_profiles(rows,{1:'2026-01-01'})
        self.assertEqual(p.iloc[0].possessions,20);self.assertEqual(p.iloc[0].players,'1,2,3,4,5')


class SettlementTests(unittest.TestCase):
    def test_append_only_settlement_and_monitoring(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'source.db';side=Path(tmp)/'settlements.db'
            with sqlite3.connect(db) as c:
                c.executescript((ROOT/'nba_platform/engine_schema.sql').read_text())
                c.execute('CREATE TABLE schedule_games(game_id INTEGER,status_state TEXT,tipoff_at TEXT)')
                c.execute('CREATE TABLE player_game_stats(player_id INTEGER,game_id INTEGER,minutes REAL,points INTEGER)')
                c.execute("INSERT INTO schedule_games VALUES(1,'final','2026-01-02T20:00:00+00:00')")
                c.execute('INSERT INTO player_game_stats VALUES(1,1,30,25)')
                record=dict(prediction_id='test',created_at='2026-01-02T19:00:00+00:00',game_id=1,game_date='2026-01-02',
                    player_id=1,player_name='Test',team_name='A',opponent_name='B',is_home=1,prop_type='points',user_line=24.5,
                    projection=24,over_probability=.6,under_probability=.4,push_probability=0,recommendation='PASS',
                    model_version='fixture',model_status='EXPERIMENTAL',expected_minutes=30,confidence_json='{}',
                    context_json='{}',supporting_json='[]',risks_json='[]',freshness_json='[]',input_hash='test')
                c.execute('INSERT INTO prop_predictions('+','.join(record)+') VALUES('+','.join('?' for _ in record)+')',list(record.values()))
                before=c.execute('SELECT * FROM prop_predictions').fetchall()
            self.assertEqual(settle(db,side)['added'],1);self.assertEqual(settle(db,side)['added'],0)
            report=monitoring_report(db,side);self.assertEqual(report['settled_predictions'],1)
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute('SELECT * FROM prop_predictions').fetchall(),before)
                c.execute('UPDATE player_game_stats SET points=24')
            self.assertEqual(settle(db,side)['added'],1)
            with sqlite3.connect(side) as c:self.assertEqual(c.execute('SELECT count(*) FROM settlements').fetchone()[0],2)

    def test_integer_push(self):self.assertEqual(outcome(25,25),'PUSH')


if __name__=='__main__':unittest.main()
