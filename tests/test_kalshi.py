import copy
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import Mock, patch
import requests
from nba_platform.bootstrap import create_database
from nba_platform.config import utc_now, load_config
from nba_platform.query import parse_query
from markets.kalshi_client import KalshiClient, KalshiError
from markets.kalshi_parser import normalize_market, nba_series, discrete_line, discrete_probability, freshness
from markets.opportunity_scanner import compare, select_top, get_top_opportunities, load_settings, scan
from markets.market_mapper import MarketMapper
from markets.storage import save_scan, TABLES

FIXTURE=json.loads((Path(__file__).parent/'fixtures/kalshi/points.json').read_text())


def market():
    f=copy.deepcopy(FIXTURE)
    m=normalize_market(f['market'],f['event'],f['series'],utc_now())
    m.update(mapping_status='MAPPED',close_time=(datetime.now(timezone.utc)+timedelta(days=2)).isoformat())
    return m


def model():
    return dict(projection=11.2,model_yes_probability=.7,model_no_probability=.3,model_status='VALIDATED',
                risk_flags=['NO_RECOMMENDATION_THRESHOLD_CONFIGURED'],confidence={'ece':.03})


class ParserTests(unittest.TestCase):
    def test_live_fixture(self):
        m=market();self.assertEqual(m['player_name'],'Jalen Smith');self.assertEqual(m['prop_type'],'points')
        self.assertEqual(m['integer_threshold'],10);self.assertEqual(m['equivalent_half_point_line'],9.5)
        self.assertEqual(m['game_date'],'2026-11-13');self.assertEqual(m['game_teams'],['Atlanta','Chicago'])
        self.assertAlmostEqual(m['yes_ask'],.8)
    def test_detection_no_prefix_dependency(self):
        self.assertTrue(nba_series({'ticker':'NEW','title':'NBA Player Points'}))
        for title in ['WNBA Player Points','NCAA basketball','NBA and WNBA players','NFL Player Points']:
            self.assertFalse(nba_series({'title':title}))
    def test_all_supported_props(self):
        for stat,prop in [('points','points'),('rebounds','rebounds'),('assists','assists'),('threes','threes'),
                          ('turnovers','turnovers'),('field goals made','fgm'),('field goal attempts','fga'),
                          ('points + rebounds + assists','pra'),('points + rebounds','pr'),
                          ('points + assists','pa'),('rebounds + assists','ra')]:
            f=copy.deepcopy(FIXTURE);f['market']['rules_primary']=f['market']['rules_primary'].replace('points',stat)
            f['market']['title']=f['market']['title'].replace('points',stat)
            m=normalize_market(f['market'],f['event'],f['series'],utc_now())
            self.assertEqual(m['mapping_status'],'PARSED',stat);self.assertEqual(m['prop_type'],prop)
    def test_threshold_operators_and_equivalence(self):
        for op,line,side in [('>=',29.5,'over'),('>',30.5,'over'),('<=',30.5,'under'),('<',29.5,'under'),('==',30.,'push')]:
            self.assertEqual(discrete_line(op,30),(line,side))
            p={'over':.6,'under':.3,'push':.1};q=discrete_probability(p,op,30)
            self.assertEqual(q['yes'],p[side]);self.assertAlmostEqual(q['yes']+q['no'],1);self.assertEqual(q['push'],0)
        for n in range(1,41):
            # Direct finite empirical distribution proves the event sets coincide.
            self.assertEqual(sum(x>=n for x in range(50)),sum(x>discrete_line('>=',n)[0] for x in range(50)))
        with self.assertRaises(ValueError):discrete_line('>=',2.5)
    def test_variants_malformed_and_conflicting_strikes(self):
        for change,reason in [({'rules_primary':'Who wins?'},'UNRECOGNIZED_RESOLUTION_RULE'),
                              ({'floor_strike':10},'RULE_STRIKE_CONFLICT'),
                              ({'title':'Jalen Smith: 11+ points'},'TITLE_RULE_CONFLICT'),
                              ({'title':'Jalen Smith protected points'},'UNSUPPORTED_CONTRACT_VARIANT'),
                              ({'market_type':'scalar'},'NON_BINARY_CONTRACT')]:
            f=copy.deepcopy(FIXTURE);f['market'].update(change)
            m=normalize_market(f['market'],f['event'],f['series'],utc_now());self.assertEqual(m['mapping_reason'],reason)
        f=copy.deepcopy(FIXTURE);f['market']['rules_primary']=f['market']['rules_primary'].replace('points','blocks')
        self.assertEqual(normalize_market(f['market'],f['event'],f['series'],utc_now())['mapping_reason'],'UNSUPPORTED_PROP')
    def test_price_missing_invalid_legacy(self):
        f=copy.deepcopy(FIXTURE);f['market'].pop('yes_ask_dollars');f['market']['yes_ask']=52
        m=normalize_market(f['market'],f['event'],f['series'],utc_now());self.assertEqual(m['yes_ask'],.52)
        f['market']['yes_ask_dollars']='nan'
        self.assertIsNone(normalize_market(f['market'],f['event'],f['series'],utc_now())['yes_ask'])
        f['market'].pop('yes_ask_dollars');f['market'].pop('yes_ask')
        self.assertIsNone(normalize_market(f['market'],f['event'],f['series'],utc_now())['yes_ask'])
    def test_freshness(self):
        self.assertEqual(freshness(utc_now(),300),'FRESH')
        self.assertEqual(freshness('2020-01-01T00:00:00Z',300),'STALE_OR_UNKNOWN')
        self.assertEqual(freshness('bad',300),'STALE_OR_UNKNOWN')
    def test_existing_query_formats(self):
        for text,prop in [('Stephen Curry points 28.5','points'),('What about 4.5 threes?','threes'),
                          ('Jokic rebounds 12.5','rebounds'),('LeBron assists 7.5','assists'),
                          ('Curry field goal attempts 20.5','fga'),('Jayson Tatum PRA 42.5','pra')]:
            self.assertEqual(parse_query(text).prop,prop)


class ClientTests(unittest.TestCase):
    def client(self):
        settings=load_settings();settings.update(request_delay_seconds=0,attempts=2)
        return KalshiClient(settings,session=Mock(),sleep=lambda _:None)
    def test_pagination_dedup_and_guard(self):
        c=self.client();c.get=Mock(side_effect=[{'markets':[{'ticker':'A'}],'cursor':'x'}, {'markets':[{'ticker':'A'},{'ticker':'B'}],'cursor':''}])
        self.assertEqual([x['ticker'] for x in c.all('/markets','markets')],['A','B'])
        c.get=Mock(return_value={'markets':[],'cursor':'again'})
        with self.assertRaisesRegex(KalshiError,'repeated'):c.all('/markets','markets')
    def test_get_only_and_safe_errors(self):
        c=self.client()
        for route in ['/portfolio/orders','https://attacker.test/markets','/markets/../../portfolio/orders','/markets/A?secret=x']:
            with self.assertRaises(KalshiError):c.get(route)
        c.session.get.assert_not_called()
        c.session.get.side_effect=requests.RequestException('secret-credential')
        with self.assertRaises(KalshiError) as caught:c.get('/markets')
        self.assertNotIn('secret',str(caught.exception));self.assertEqual(c.session.get.call_count,2)
        self.assertFalse(c.session.trust_env)
    def test_retry_and_redirect(self):
        c=self.client();c.session.get.side_effect=[Mock(status_code=429),Mock(status_code=200,json=lambda:{'markets':[]})]
        self.assertEqual(c.get('/markets'),{'markets':[]})
        self.assertFalse(c.session.get.call_args.kwargs['allow_redirects'])
        c.session.get.side_effect=None;c.session.get.return_value=Mock(status_code=302)
        with self.assertRaisesRegex(KalshiError,'302'):c.get('/markets')


class ComparisonTests(unittest.TestCase):
    def test_model_market_pass_and_candidate(self):
        m=market();m['yes_ask']=.5;m['yes_bid']=.4;s=load_settings();s['minimum_raw_edge']=None;r=compare(m,model(),s)
        self.assertAlmostEqual(r['raw_yes_edge'],.2);self.assertEqual(r['comparison_status'],'MARKET_PASS')
        s['minimum_raw_edge']=.05;self.assertEqual(compare(m,model(),s)['comparison_status'],'ACTIONABLE_CANDIDATE')
        for flag in ['PLAYER_OUT','STALE_DATA','LINEUP_UNKNOWN_OR_STALE']:
            p=model();p['risk_flags'].append(flag);self.assertEqual(compare(m,p,s)['comparison_status'],'MODEL_PASS')
        p=model();p['model_status']='NOT_READY';self.assertEqual(compare(m,p,s)['comparison_status'],'MODEL_PASS')
    def test_no_side_and_missing_yes(self):
        m=market();m['yes_ask']=None;s=load_settings();s['minimum_raw_edge']=.01
        r=compare(m,model(),s);self.assertIsNone(r['raw_yes_edge']);self.assertAlmostEqual(r['raw_no_edge'],.04)
        self.assertEqual(r['best_side'],'NO')
    def test_stale_closed_and_crossed_quotes(self):
        s=load_settings();m=market();m['fetched_at']='2020-01-01T00:00:00Z'
        self.assertIsNone(compare(m,model(),s)['raw_yes_edge'])
        m=market();m['status']='closed';self.assertIsNone(compare(m,model(),s)['raw_no_edge'])
        m=market();m['yes_bid']=.99;self.assertIsNone(compare(m,model(),s)['raw_yes_edge'])
    def test_ranking_and_filters(self):
        s=load_settings();s['minimum_raw_edge']=0
        rows=[]
        for i,ask in enumerate([.5,.4,.6]):
            m=market();m.update(ticker=str(i),yes_ask=ask,yes_bid=.1,team='Chicago Bulls',game_id=1)
            rows.append(compare(m,model(),s))
        top=get_top_opportunities(records=rows,limit=2,prop='points',team='Chicago',maximum_ece=.04)
        self.assertEqual([r['market']['ticker'] for r in top],['1','0'])
        self.assertEqual(select_top(rows,player='Curry'),[])
        self.assertEqual(select_top(rows,minimum_raw_edge=.5),[])
    def test_append_idempotence_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'test.db';sqlite3.connect(db).close();r=compare(market(),model(),load_settings());r['source']=FIXTURE
            report={'scan_id':'a','started_at':utc_now()};save_scan(db,report,[r]);save_scan(db,report,[r])
            report2=dict(report,scan_id='b');save_scan(db,report2,[r])
            with sqlite3.connect(db) as c:
                for t in TABLES:self.assertEqual(c.execute('select count(*) from '+t).fetchone()[0],2)
            with self.assertRaisesRegex(ValueError,'preserved'):save_scan(db,dict(report,status='changed'),[r])


class MapperTests(unittest.TestCase):
    def test_attachment_and_game_guard(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=load_config();cfg['database']=str(Path(d)/'test.db')
            game={'id':7,'date':'2026-11-13','datetime':(datetime.now(timezone.utc)+timedelta(days=2)).isoformat(),
                'status_state':'scheduled','status':'Scheduled','home_team':{'id':1,'full_name':'Chicago Bulls','city':'Chicago'},
                'visitor_team':{'id':2,'full_name':'Atlanta Hawks','city':'Atlanta'}}
            with sqlite3.connect(cfg['database']) as c:
                c.execute('create table schedule_games(game_id integer,game_date text,raw_json text)');c.execute('insert into schedule_games values(?,?,?)',(7,'2026-11-13',json.dumps(game)))
            e=Mock();e.players.return_value=[{'player_id':1,'player_name':'Jalen Smith'}]
            response=dict(player_name='Jalen Smith',game_id=7,game_date='2026-11-13',team_name='Chicago Bulls',opponent_name='Atlanta Hawks',
                risks_json='[]',context_json='{}',over_probability=.7,under_probability=.3,push_probability=0,user_line=9.5,
                model_version='active',model_status='VALIDATED',features_json='{}',projection=12,prediction_id='p',created_at=utc_now(),
                confidence_json='{"ece":0.03}',expected_minutes=25,freshness_json='[]',injury_status='Available',lineup_status='Unknown')
            e.ask.return_value=response;suite=Mock(version='active',lines={'points':[.5,9.5,49.5]},chosen={'points':'direct'})
            mapper=MarketMapper(cfg,e);m=market();m['mapping_status']='PARSED'
            with patch('markets.market_mapper.load_suite',return_value=(suite,{})):
                result=mapper.attach(m)
            self.assertEqual(result['model_yes_probability'],.7);self.assertAlmostEqual(result['model_no_probability'],.3)
            self.assertEqual(m['mapping_status'],'MAPPED')
            m=market();m.update(mapping_status='PARSED',game_date='2026-11-14')
            self.assertIsNone(mapper.attach(m));self.assertEqual(m['mapping_status'],'UNMAPPED')
            m=market();m.update(mapping_status='PARSED',player_name='Jalen Smit')
            self.assertIsNone(mapper.attach(m));self.assertEqual(m['mapping_reason'],'PLAYER_NOT_UNIQUELY_RESOLVED')
            e.players.assert_called_once()


class ContinuationTests(unittest.TestCase):
    def test_batch_features_equal_original_and_no_target_day_leakage(self):
        import pandas as pd
        from markets.batch_features import BatchFeatures
        from nba_platform.prop_features import load_history, upcoming_features
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        cfg = dict(load_config(), database=str(Path(directory.name) / 'history.sqlite'))
        create_database(cfg, demo=True)
        history = load_history(cfg)
        ids=history.groupby('player_id').size().sort_values(ascending=False).index[:2]
        history=history[history.player_id.isin(ids)].copy()
        day=(history.game_date.max()+timedelta(days=3)).date().isoformat()
        pairs=[]
        for i,pid in enumerate(ids):
            prior=history[history.player_id==pid].sort_values('game_date').iloc[-1]
            p={'player_id':int(pid),'team_id':int(prior.team_id)}
            g={'id':9000000+i,'date':day,'season':int(prior.season),'home_team':{'id':p['team_id']},'visitor_team':{'id':int(prior.opponent_team_id)}}
            pairs.append((p,g))
        batch=BatchFeatures();batch.candidates=pairs
        for p,g in pairs:
            actual,cols=batch(history,cfg,p,g);expected,expected_cols=upcoming_features(history,cfg,p,g)
            self.assertEqual(cols,expected_cols)
            pd.testing.assert_frame_equal(actual[cols].reset_index(drop=True),expected[cols].reset_index(drop=True))
    def test_live_threes_and_pra_wording(self):
        for stat,prop in [('made three-pointers','threes'),('combined points, rebounds, and assists','pra')]:
            f=copy.deepcopy(FIXTURE)
            f['market']['rules_primary']=f['market']['rules_primary'].replace('points',stat)
            f['market']['title']=f['market']['title'].replace('points',stat)
            m=normalize_market(f['market'],f['event'],f['series'],utc_now())
            self.assertEqual(m['mapping_status'],'PARSED');self.assertEqual(m['prop_type'],prop)
        f=copy.deepcopy(FIXTURE);f['market']['rules_secondary']='This contract is protected.'
        self.assertEqual(normalize_market(f['market'],f['event'],f['series'],utc_now())['mapping_status'],'UNMAPPED')
    def test_old_model_and_started_game_cannot_be_candidates(self):
        s=load_settings();m=market();m.update(yes_ask=.4,yes_bid=.3)
        for field in ('model_as_of','game_tipoff'):
            p=model();p[field]='2020-01-01T00:00:00Z'
            r=compare(m,p,s);self.assertEqual(r['comparison_status'],'MODEL_PASS')
    def test_actionable_api_and_cli_filters(self):
        import contextlib,io
        import scan_kalshi
        from markets.opportunity_scanner import get_actionable_opportunities
        m=market();m.update(yes_ask=.4,yes_bid=.3,prop_type='assists')
        r=compare(m,model(),load_settings())
        self.assertEqual(len(get_actionable_opportunities(records=[r])),1)
        report=dict(status='COMPLETE',markets_examined=1,player_props_detected=1,mapped=1,probabilities_attached=1,unmapped=0,scan_id='fixture')
        for args in [['--json','--top','6','--prop','assists','--min-edge','.05','--include-passes'],['--json','--all'],['--json','--candidates-only']]:
            out=io.StringIO()
            with patch('sys.argv',['scan_kalshi.py']+args),patch('scan_kalshi.scan',return_value=(report,[r])),contextlib.redirect_stdout(out):
                self.assertEqual(scan_kalshi.main(),0)
            data=json.loads(out.getvalue());self.assertEqual(len(data['opportunities']),1)
        self.assertIn('RAW',scan_kalshi.render(report,[r]).upper())
    def test_scan_refresh_and_repeated_append(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=load_config();cfg['database']=str(Path(d)/'scan.db');sqlite3.connect(cfg['database']).close()
            f=copy.deepcopy(FIXTURE);f['market']['close_time']=(datetime.now(timezone.utc)+timedelta(days=2)).isoformat()
            client=Mock();client.series.return_value=[f['series']];client.events.return_value=[f['event']]
            latest=dict(f['market'],yes_ask_dollars='0.5000',yes_bid_dollars='0.4000')
            mapper=Mock()
            def attach(m):m['mapping_status']='MAPPED';return model()
            mapper.attach.side_effect=attach
            client.markets.side_effect=[[f['market']],[latest],[f['market']],[latest]]
            a,rows=scan(cfg,load_settings(),client,mapper);b,_=scan(cfg,load_settings(),client,mapper)
            self.assertNotEqual(a['scan_id'],b['scan_id']);self.assertAlmostEqual(rows[0]['raw_yes_edge'],.2)
            self.assertEqual(rows[0]['source']['market']['yes_ask_dollars'],'0.8000')
            self.assertEqual(rows[0]['source']['quote_refresh']['market']['yes_ask_dollars'],'0.5000')
            with sqlite3.connect(cfg['database']) as c:self.assertEqual(c.execute('select count(*) from kalshi_scan_runs').fetchone()[0],2)
    def test_contract_change_rejects_old_probability(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=load_config();cfg['database']=str(Path(d)/'scan.db');sqlite3.connect(cfg['database']).close()
            f=copy.deepcopy(FIXTURE);client=Mock();client.series.return_value=[f['series']];client.events.return_value=[f['event']]
            changed=dict(f['market'],rules_primary='Changed settlement')
            client.markets.side_effect=[[f['market']],[changed]]
            mapper=Mock()
            def attach(m):m['mapping_status']='MAPPED';return model()
            mapper.attach.side_effect=attach
            _,rows=scan(cfg,load_settings(),client,mapper)
            self.assertEqual(rows[0]['comparison_status'],'UNMAPPED');self.assertIsNone(rows[0]['model'])

    def test_started_contract_never_calls_next_game_model(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=load_config();cfg['database']=str(Path(d)/'started.db')
            g={'id':7,'date':'2026-11-13','datetime':'2026-01-01T00:00:00Z','status':'Final','status_state':'final',
               'home_team':{'city':'Chicago'},'visitor_team':{'city':'Atlanta'}}
            with sqlite3.connect(cfg['database']) as c:
                c.execute('create table schedule_games(game_id integer,game_date text,raw_json text)')
                c.execute('insert into schedule_games values(?,?,?)',(7,g['date'],json.dumps(g)))
            e=Mock();mapper=MarketMapper(cfg,e);m=market();m['mapping_status']='PARSED'
            self.assertIsNone(mapper.attach(m));e.ask.assert_not_called()
            self.assertEqual(m['mapping_reason'],'MARKET_GAME_ALREADY_STARTED_OR_FINISHED')
