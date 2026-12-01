"""Offline integration tests. Synthetic API fixtures never enter the production database."""
import contextlib
import copy
import io
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from nba_platform.config import ROOT, load_config, utc_now, today
from nba_platform.bootstrap import PARITY_DAY, create_database
from nba_platform.prop_features import load_history
from nba_platform.storage import connect, initialize, freshness
from nba_platform.features import FeatureBuilder, load_model, calendar_split, validate_frame
from nba_platform.data import (discover_games, discover_rosters, update_data, update_injuries, pregame)
from nba_platform.predictions import predict_games
from nba_platform.trading import strategy_decision, risk_decision, execute


class FixtureClient:
    """Explicit fixture client, not a live API verification."""
    def __init__(self, game, players=None, stats=None):
        self.game=game; self.players=players or []; self.stats=stats or []; self.calls=[]
    def all(self, endpoint, params=None):
        self.calls.append((endpoint,params))
        if endpoint=='/v1/games':
            if params['start_date']<=self.game['date'][:10]<=params['end_date']: return [self.game]
            return []
        if endpoint=='/v1/players/active': return self.players
        if endpoint=='/v1/player_injuries': return []
        if endpoint=='/v1/stats': return self.stats
        if endpoint=='/nba/v2/stats/advanced':
            return [dict(player=s['player'],game=s['game'],period=0,pace=99.) for s in self.stats]
        raise AssertionError(endpoint)


class PlatformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.base=Path(cls.temp.name)/'base.db'
        create_database(dict(load_config(), database=str(cls.base)), demo=True)
        # Independent golden row generated using the unchanged original V3 builder.
        cls.golden_row = pd.Series(json.loads((ROOT/'tests/fixtures/v3_feature_golden.json').read_text()))

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def setUp(self):
        self.db=Path(self.temp.name)/(self._testMethodName+'.db')
        with sqlite3.connect(self.base) as src:
            with sqlite3.connect(self.db) as dst: src.backup(dst)
        self.cfg=load_config(); self.cfg.update(database=str(self.db),export_csv=False,request_delay_seconds=0)
        initialize(self.cfg)
        self.model,_=load_model(self.cfg)

    def test_private_history_override_is_opt_in_and_keeps_write_database_local(self):
        with tempfile.TemporaryDirectory() as directory:
            history = Path(directory) / 'private-history.sqlite'
            sqlite3.connect(history).close()
            portable = load_config()
            with patch.dict(os.environ, {'NBA_TRADER_DB_PATH': str(history)}):
                live = load_config(use_private_history=True)
            self.assertNotIn('historical_database', portable)
            self.assertEqual(live['database'], portable['database'])
            self.assertEqual(live['historical_database'], str(history.resolve()))
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop('NBA_TRADER_DB_PATH', None)
                with patch('nba_platform.config.dotenv_values',
                           return_value={'NBA_TRADER_DB_PATH': str(history)}):
                    from_file = load_config(use_private_history=True)
            self.assertEqual(from_file['historical_database'], str(history.resolve()))
            with patch.dict(os.environ, {'NBA_TRADER_DB_PATH': ''}):
                disabled = load_config(use_private_history=True)
            self.assertNotIn('historical_database', disabled)
            with patch.dict(os.environ, {'NBA_TRADER_DB_PATH': live['database']}):
                with self.assertRaisesRegex(ValueError, 'separate'):
                    load_config(use_private_history=True)

    def test_history_reads_private_source_without_writing_it(self):
        local = Path(self.temp.name) / 'local-writes.sqlite'
        config = dict(load_config(), database=str(local), historical_database=str(self.base))
        create_database(config)
        history = load_history(config)
        with connect(self.base, readonly=True) as db:
            source_rows = db.execute('SELECT COUNT(*) FROM player_game_stats').fetchone()[0]
            self.assertEqual(len(history), source_rows)
        with connect(local, readonly=True) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM player_game_stats').fetchone()[0], 0)

    def context(self, future=False):
        r=self.golden_row
        day=(datetime.now(timezone.utc)+timedelta(days=2)).date().isoformat() if future else PARITY_DAY.isoformat()
        home_id=int(r.team_id if r.is_home else r.opponent_team_id)
        away_id=int(r.opponent_team_id if r.is_home else r.team_id)
        game=dict(id=999999991,date=day,datetime=day+'T23:59:00+00:00',season=int(r.season),
                  status='Scheduled',status_state='scheduled',period=0,postseason=bool(r.postseason),
                  home_team=dict(id=home_id,full_name='Fixture home'),visitor_team=dict(id=away_id,full_name='Fixture away'))
        player=dict(player_id=int(r.player_id),player_name='Fixture player',team_id=int(r.team_id),team_name='Fixture team')
        return player,game

    def ready(self):
        with connect(self.db) as c:
            for source in ['games','advanced','injuries','schedule','rosters']: freshness(c,source,True)
            c.execute('INSERT INTO injury_batches VALUES(?,0)',(utc_now(),))

    def test_schema_model_and_training_parity(self):
        player,game=self.context()
        frame=FeatureBuilder(self.cfg,self.model).build(player,game)
        expected=pd.DataFrame([self.golden_row[list(self.model.feature_names_in_)]],dtype=float).reset_index(drop=True)
        pd.testing.assert_frame_equal(frame,expected,check_exact=False,rtol=1e-9,atol=1e-9)
        self.assertFalse(any(c.startswith('target_') for c in frame))
        self.assertEqual(len(frame.columns),119)
        self.assertEqual(len(self.model.predict(frame)),1)
        with self.assertRaises(ValueError): validate_frame(frame.drop(columns=['last5_ppg']),list(frame.columns))

    def test_replay_excludes_target_date_and_future(self):
        player,game=self.context()
        before=FeatureBuilder(self.cfg,self.model).build(player,game)
        with connect(self.db) as c:
            c.execute('UPDATE player_game_stats SET points=9999,minutes=9999,home_team_score=9999,visitor_team_score=9999 WHERE date(game_date)>=?',(game['date'],))
            c.execute('UPDATE player_advanced_stats SET pace=9999,usage_percentage=9999 WHERE date(game_date)>=?',(game['date'],))
        after=FeatureBuilder(self.cfg,self.model).build(player,game)
        pd.testing.assert_frame_equal(before,after)
        with connect(self.db) as c:
            c.execute('DELETE FROM player_advanced_stats WHERE date(game_date)>=?',(game['date'],))
            c.execute('DELETE FROM player_game_stats WHERE date(game_date)>=?',(game['date'],))
        truncated=FeatureBuilder(self.cfg,self.model).build(player,game)
        pd.testing.assert_frame_equal(before,truncated)

    def test_calendar_split(self):
        frame=pd.DataFrame({'game_date':['2026-01-01']*3+['2026-01-02']*4+['2026-01-03']*3})
        train,test=calendar_split(frame)
        self.assertLess(train.game_date.max(),test.game_date.min())

    def test_discovery_and_current_rosters(self):
        p,g=self.context(True)
        players=[dict(id=p['player_id'],first_name='Fixture',last_name='Player',team=g['home_team']),
                 dict(id=999999992,first_name='Fixture',last_name='Other',team=g['visitor_team'])]
        client=FixtureClient(g,players)
        games=discover_games(self.cfg,client)
        self.assertEqual([g['id']],[x['id'] for x in games])
        roster=discover_rosters(self.cfg,client,games)
        self.assertEqual({x['team_id'] for x in roster},{g['home_team']['id'],g['visitor_team']['id']})
        self.assertTrue(pregame(g))
        self.assertFalse(pregame(dict(g,status_state='in_progress')))
        self.assertFalse(pregame(dict(g,datetime=None)))

    def test_updater_idempotence_and_preservation(self):
        _,g=self.context(True)
        g.update(date=today(self.cfg).isoformat(),status='Final',status_state='final',
                 home_team_score=15,visitor_team_score=14)
        stats=[dict(player={'id':999999980+i},team={'id':g[k]['id']},
                    game={'id':g['id'],'season':g['season'],'date':g['date']},min='20:30',pts=15-i)
               for i,k in enumerate(['home_team','visitor_team'])]
        client=FixtureClient(g,stats=stats)
        with connect(self.db) as c: original=[tuple(r) for r in c.execute('SELECT * FROM player_game_stats ORDER BY player_id,game_id')]
        with contextlib.redirect_stdout(io.StringIO()):
            one=update_data(self.cfg,client); two=update_data(self.cfg,client)
        self.assertEqual(one['player_rows_inserted'],2)
        self.assertEqual(two['player_rows_inserted'],0)
        self.assertEqual(two['duplicates_skipped'],2)
        with connect(self.db) as c:
            self.assertEqual(c.execute('PRAGMA quick_check').fetchone()[0],'ok')
            remaining=[tuple(r) for r in c.execute('SELECT * FROM player_game_stats WHERE game_id!=? ORDER BY player_id,game_id',(g['id'],))]
            self.assertEqual(original,remaining)
            self.assertFalse(c.execute('SELECT player_id,game_id,COUNT(*) FROM player_game_stats GROUP BY player_id,game_id HAVING COUNT(*)>1').fetchall())

    def test_prediction_idempotence_and_injury_skip(self):
        p,g=self.context(True); self.ready()
        with contextlib.redirect_stdout(io.StringIO()):
            one=predict_games(self.cfg,[g],[p],'test1')
            two=predict_games(self.cfg,[g],[p],'test2')
        self.assertEqual(one['predicted'],1); self.assertEqual(two['new_records'],0)
        with connect(self.db) as c:
            stamp=c.execute('SELECT MAX(captured_at) FROM injury_batches').fetchone()[0]
            c.execute('INSERT INTO injury_snapshots(captured_at,player_id,status) VALUES(?,?,?)',(stamp,p['player_id'],'Out'))
        with contextlib.redirect_stdout(io.StringIO()): three=predict_games(self.cfg,[g],[p],'test3')
        self.assertEqual(three['skipped'],1)
        with connect(self.db) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM predictions WHERE game_id=?',(g['id'],)).fetchone()[0],2)
            self.assertEqual(c.execute("SELECT injury_status FROM predictions WHERE status='SKIPPED'").fetchone()[0],'Out')

    def test_empty_injury_snapshot_clears_old_status(self):
        p,g=self.context(True); self.ready()
        with connect(self.db) as c:
            c.execute('INSERT INTO injury_snapshots(captured_at,player_id,status) VALUES(?,?,?)',('2000-01-01T00:00:00+00:00',p['player_id'],'Out'))
        update_injuries(self.cfg,FixtureClient(g))
        with contextlib.redirect_stdout(io.StringIO()): result=predict_games(self.cfg,[g],[p],'test')
        self.assertEqual(result['predicted'],1)

    def test_stale_data_blocks_predictions(self):
        p,g=self.context(True)
        with connect(self.db) as c:
            c.execute("UPDATE data_freshness SET last_success='2000-01-01T00:00:00+00:00'")
        with self.assertRaisesRegex(RuntimeError,'Required data'): predict_games(self.cfg,[g],[p],'test')

    def test_bad_player_does_not_stop_batch(self):
        p,g=self.context(True); self.ready()
        bad=dict(p,player_id=999999993)
        with contextlib.redirect_stdout(io.StringIO()): result=predict_games(self.cfg,[g],[bad,p],'test')
        self.assertEqual(result['skipped'],1); self.assertEqual(result['predicted'],1)

    def test_safety_and_unconfigured_strategy(self):
        self.assertEqual(strategy_decision({},self.cfg['strategy']).reason,'NO_STRATEGY_CONFIGURED')
        self.assertFalse(risk_decision({},self.cfg['risk']).accepted)
        with self.assertRaises(RuntimeError): execute()
        with connect(self.db) as c:
            with self.assertRaises(sqlite3.IntegrityError): c.execute("INSERT INTO trades(trade_id,mode) VALUES('live','LIVE')")
            c.execute("INSERT INTO trades(trade_id,mode,status) VALUES('paper','PAPER','OPEN')")
            with self.assertRaises(sqlite3.IntegrityError): c.execute("UPDATE trades SET mode='LIVE'")

    def test_dashboard_empty_and_prediction_data(self):
        from streamlit.testing.v1 import AppTest
        path=Path(self.temp.name)/'dashboard_config.json'; path.write_text(json.dumps(self.cfg))
        with patch.dict(os.environ,{'NBA_CONFIG':str(path)}):
            app=AppTest.from_file(str(ROOT/'dashboard.py')).run(timeout=30)
            self.assertEqual(len(app.exception),0)
            p,g=self.context(True); self.ready()
            with contextlib.redirect_stdout(io.StringIO()): predict_games(self.cfg,[g],[p],'dashboard')
            app.run(timeout=30)
            self.assertEqual(len(app.exception),0)
            self.assertEqual(len(app.tabs),10)


if __name__=='__main__': unittest.main()
