import contextlib
import io
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch,Mock
import numpy as np
import pandas as pd
import requests
from nba_platform.config import load_config,today,utc_now
from nba_platform.bootstrap import create_database
from nba_platform.storage import connect,freshness
from nba_platform.query import parse_query,resolve_player
from nba_platform.prop_features import build_features,load_history,upcoming_features,CORE,COMBOS
from nba_platform.prop_models import load_suite
from nba_platform.engine import QueryEngine,recommendation,format_response
from nba_platform.data import save_schedule
from nba_platform.api import NBAClient,APIError


class ParsingTests(unittest.TestCase):
    def test_aliases(self):
        for query,prop in [('Yo what are the odds Stephen Curry gets over 28.5 points tonight?','points'),
            ('Jokic rebounds 12.5','rebounds'),('LeBron assists 7.5','assists'),('Curry 4.5 threes','threes'),
            ('Tatum PRA 42.5','pra'),('Curry points + rebounds 32.5','pr'),('Curry points assists 32.5','pa'),
            ('Jokic rebounds assists 22.5','ra'),('Curry field goal attempts 20.5','fga'),
            ('Curry FGM 10.5','fgm'),('Curry TO 3.5','turnovers'),('Curry 3pm 4.5','threes')]:
            self.assertEqual(parse_query(query).prop,prop)
    def test_ambiguity_and_fuzzy(self):
        players=[dict(player_id=1,player_name='Stephen Curry'),dict(player_id=2,player_name='Seth Curry')]
        with self.assertRaisesRegex(ValueError,'Ambiguous'):resolve_player('Curry',players)
        self.assertEqual(resolve_player('Stephen Cury',players)['player_id'],1)
        self.assertEqual(resolve_player('',players,2)['player_id'],2)
        self.assertEqual(parse_query('What about 4.5 threes?').name,'')
        with self.assertRaisesRegex(ValueError,'not supported'):parse_query('Curry steals 1.5')
    def test_experimental_and_out_guards(self):
        settings={'minimum_probability':.55};p={'over':.9,'under':.1,'push':0}
        self.assertEqual(recommendation('EXPERIMENTAL',p,[],settings),'PASS')
        self.assertEqual(recommendation('VALIDATED',p,['PLAYER_OUT'],settings),'INVALID')
        self.assertEqual(recommendation('VALIDATED',p,['STALE_DATA'],settings),'PASS')
        self.assertEqual(recommendation('VALIDATED',p,[],settings),'OVER')
    def test_secret_not_in_error(self):
        cfg=load_config();cfg.update(api_attempts=1,request_delay_seconds=0)
        with patch.dict('os.environ',{'BALLDONTLIE_API_KEY':'test-secret-never-log'}):
            client=NBAClient(cfg)
            with patch.object(client.session,'get',side_effect=requests.RequestException('test-secret-never-log')):
                with self.assertRaises(APIError) as caught:client.get('/v1/games',{})
        self.assertNotIn('test-secret',str(caught.exception))
    def test_negative_line(self):
        with self.assertRaisesRegex(ValueError,'nonnegative'):parse_query('Curry points -2.5')
    def test_pagination_guard(self):
        cfg=load_config()
        with patch.dict('os.environ',{'BALLDONTLIE_API_KEY':'fixture'}):client=NBAClient(cfg)
        with patch.object(client,'get',return_value={'data':[],'meta':{'next_cursor':1}}):
            with self.assertRaisesRegex(APIError,'repeated'):client.all('/v1/games')


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.db=Path(cls.temp.name)/'engine.db'
        cls.cfg=load_config()
        cls.cfg['database']=str(cls.db)
        create_database(cls.cfg, demo=True)
        cls.history=load_history(cls.cfg)
        cls.suite, cls.registry_row=load_suite(cls.cfg, 'points')
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def test_invalid_box_scores_rejected(self):
        from nba_platform.data import save_basic
        game=dict(id=999999994,date=str(today(self.cfg)),season=2026,home_team={'id':1},visitor_team={'id':2},
                  home_team_score=10,visitor_team_score=9,postseason=False)
        rows=[dict(player={'id':999999950+i},team={'id':i+1},game={'id':game['id']},min='20:00',pts=10-i,
                   fgm=20,fga=10) for i in range(2)]
        with self.assertRaisesRegex(ValueError,'invalid box-score'):
            with connect(self.db) as c:save_basic(c,rows,game)
        with connect(self.db) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM player_game_stats WHERE game_id=?',(game['id'],)).fetchone()[0],0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM raw_stat_records WHERE game_id=?',(game['id'],)).fetchone()[0],0)

    def test_generalized_replay(self):
        history=self.history[self.history.player_id.isin(self.history.player_id.unique()[:3])].copy()
        frame,cols=build_features(history,self.cfg)
        original=frame.iloc[-20];cutoff=original.game_date
        changed=history.copy();changed.loc[changed.game_date>=cutoff,['points','minutes','fga','pace']]=999
        replay,_=build_features(changed,self.cfg)
        lhs=frame.loc[frame.game_date==cutoff,cols].reset_index(drop=True)
        rhs=replay.loc[replay.game_date==cutoff,cols].reset_index(drop=True)
        pd.testing.assert_frame_equal(lhs,rhs)
        self.assertFalse(any(c.startswith('target_') for c in cols))
    def test_distribution_and_combos(self):
        self.assertEqual(self.registry_row['model_version'], 'props_v1_20261112')
        frame=pd.DataFrame({c:[1.0] for c in self.suite.columns})
        frame['minutes_last20']=30
        means=self.suite.all_projections(frame)
        for combo,parts in COMBOS.items():
            self.assertAlmostEqual(means[combo][0],sum(means[p][0] for p in parts))
        for prop in CORE+list(COMBOS):
            previous=1
            for line in [0,1,4.5,12.5,28.5,40,100]:
                p=self.suite.probabilities(means,frame,prop,line)
                self.assertAlmostEqual(sum(p.values()),1)
                self.assertTrue(all(0<=v<=1 for v in p.values()))
                self.assertLessEqual(p['over'],previous+1e-9);previous=p['over']
                if line%1:self.assertEqual(p['push'],0)
    def test_query_persistence_context_and_injury_change(self):
        day=str(today(self.cfg)+timedelta(days=2));game=dict(id=999999997,date=day,datetime=day+'T23:59:00+00:00',season=2026,
            status_state='scheduled',status='Scheduled',postseason=False,home_team={'id':10,'full_name':'Demo Blue'},
            visitor_team={'id':14,'full_name':'Demo Gold'})
        with connect(self.db) as c:
            player=c.execute("SELECT * FROM players WHERE first_name='Demo' AND last_name='Guard'").fetchone()
            self.assertIsNotNone(player);stamp=utc_now()
            for source in ['games','injuries','rosters','schedule','lineups']:freshness(c,source,True,timestamp=stamp)
            c.execute('INSERT INTO injury_batches VALUES(?,0)',(stamp,))
            c.execute('INSERT INTO roster_snapshots VALUES(?,?,?,?,?)',(stamp,player['player_id'],'Demo Guard',10,'Demo Blue'))
            save_schedule(c,[game],stamp)
        engine=QueryEngine(self.cfg,offline=True)
        first=engine.ask('Demo Guard points 20.5');again=engine.ask('Demo Guard points 20.5')
        self.assertEqual(first['prediction_id'],again['prediction_id'])
        self.assertEqual(first['recommendation'],'PASS')
        self.assertEqual(first['model_version'],'props_v1_20261112')
        self.assertIsNotNone(first['over_probability'])
        follow=engine.ask('What about 4.5 threes?')
        self.assertEqual(first['player_id'],follow['player_id']);self.assertEqual(first['game_id'],follow['game_id'])
        with connect(self.db) as c:
            stamp=utc_now();c.execute('INSERT INTO injury_batches VALUES(?,1)',(stamp,))
            c.execute('INSERT INTO injury_snapshots(captured_at,player_id,status) VALUES(?,?,?)',(stamp,player['player_id'],'Out'))
        out=engine.ask('What about 4.5 threes?')
        self.assertEqual(out['recommendation'],'INVALID');self.assertIsNone(out['over_probability'])
        self.assertIn('Model: not evaluated (player Out)',format_response(out))
        self.assertNotIn('not trained',format_response(out))
        with connect(self.db) as c:self.assertEqual(c.execute('SELECT valid FROM prop_predictions WHERE prediction_id=?',(first['prediction_id'],)).fetchone()[0],0)

    def test_insufficient_history_is_separate_from_feature_errors(self):
        for error, expected in [
            (ValueError('INSUFFICIENT_HISTORY: at least 20 prior appearances required'),
             'INSUFFICIENT_HISTORICAL_DATA'),
            (ValueError('unexpected feature failure'), 'MODEL_OR_FEATURE_ERROR'),
        ]:
            def unavailable(*_args, error=error):
                raise error
            result=QueryEngine(self.cfg,offline=True,feature_provider=unavailable).ask('Demo Guard points 20.5')
            risks=json.loads(result['risks_json'])
            self.assertEqual(result['model_status'],'NOT_READY')
            self.assertIsNone(result['over_probability'])
            self.assertIn(expected,risks)
            self.assertNotIn(
                'MODEL_OR_FEATURE_ERROR' if expected=='INSUFFICIENT_HISTORICAL_DATA'
                else 'INSUFFICIENT_HISTORICAL_DATA',risks)

if __name__=='__main__':unittest.main()
