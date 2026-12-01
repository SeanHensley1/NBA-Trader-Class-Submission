import io
import json
from pathlib import Path
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ask_trader import Chat, MARKET_UNAVAILABLE, MISSING_KEY, TOOLS, UNAVAILABLE, main
from trader_chat_tools import TraderTools, isolated_scan


def contract(ticker='HARDEN', player='James Harden', prop='assists', probability=.70,
             yes=.45, no=.65, risks=()):
    now = datetime.now(timezone.utc)
    return {
        'market': dict(ticker=ticker, player_name=player, prop_type=prop,
                       operator='>=', integer_threshold=8, mapping_status='MAPPED',
                       game_date=now.date().isoformat(), fetched_at=now.isoformat(),
                       close_time=(now + timedelta(hours=4)).isoformat(),
                       status='open', yes_bid=None, no_bid=None, yes_ask=yes, no_ask=no),
        'model': dict(projection=5.82, model_yes_probability=probability,
                      model_no_probability=1 - probability, risk_flags=list(risks),
                      model_version='production-fixture', model_status='VALIDATED',
                      confidence={'ece': .03}, expected_minutes=34,
                      displayed_context={'availability': {'teammates': [
                          {'name': 'Fixture Teammate', 'status': 'Out', 'raw': 'private-diagnostic'}]}}),
        'source': {'private_raw_field': 'never-upload-raw-data'},
    }


def dataset(*rows, at=None, status='COMPLETE'):
    return (dict(completed_at=(at or datetime.now(timezone.utc)).isoformat(),
                 markets_examined=len(rows), player_props_detected=len(rows),
                 mapped=len(rows), probabilities_attached=len(rows), status=status), list(rows))


def request(name, args, call_id='call_1'):
    arguments = args if isinstance(args, str) else json.dumps(args)
    return SimpleNamespace(output=[SimpleNamespace(type='function_call', name=name,
                                                   arguments=arguments, call_id=call_id)])


def reply(text):
    return SimpleNamespace(output=[], output_text=text)


def top(**overrides):
    args = dict(limit=6, prop_type=None, side=None, minimum_raw_edge=None,
                minimum_model_probability=None, include_model_pass=False,
                include_market_pass=False, ranking=None, game_window=None)
    return request('get_top_opportunities', dict(args, **overrides))


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.harden = contract()
        self.castle = contract('CASTLE', 'Stephon Castle', 'pra', .21, .46, .56)
        self.scanner = Mock(return_value=dataset(self.harden, self.castle))
        self.tools = TraderTools({'timezone': 'America/Los_Angeles'},
                                 {'max_quote_age_seconds': 300, 'minimum_raw_edge': .1},
                                 scanner=self.scanner)
        self.client = Mock()
        self.chat = Chat(self.client, self.tools, secrets=['secret-configured-key'])

    def run_chat(self, question, *responses):
        self.client.responses.create.side_effect = responses
        return self.chat.answer(question)

    def payload(self, index=-1):
        sent = self.client.responses.create.call_args_list[index].kwargs['input']
        return json.loads([item['output'] for item in sent if item.get('type') == 'function_call_output'][-1])

    def test_natural_language_top_opportunities(self):
        question = 'Give me the best 6 props and explain why.'
        output = self.run_chat(question, top(), reply('The model favors these contract sides.'))
        first = self.client.responses.create.call_args_list[0].kwargs
        self.assertEqual(first['input'][-1]['content'], question)
        self.assertFalse(first['store'])
        self.assertIn('1. James Harden', output)
        self.assertIn('2. Stephon Castle', output)
        self.assertFalse(any(line.startswith('3. ') for line in output.splitlines()))
        self.assertNotIn('never-upload-raw-data', json.dumps(self.payload()))

    def test_strongest_current_disagreements_query(self):
        question = 'Give me the strongest current model-vs-market disagreements and explain why.'
        arguments = {
            'limit': 6, 'prop_type': None, 'side': 'either', 'minimum_raw_edge': None,
            'minimum_model_probability': None, 'include_model_pass': True,
            'include_market_pass': True, 'ranking': 'raw_disagreement', 'game_window': None,
        }
        with patch.object(self.tools, 'get_top_opportunities',
                          wraps=self.tools.get_top_opportunities) as tool:
            self.run_chat(question, request('get_top_opportunities', arguments),
                          reply('The list is ranked by raw disagreement.'))
        tool.assert_called_once_with(**arguments)

    def test_reproduced_raw_disagreement_arguments_are_normalized(self):
        expected = {
            'limit': 6, 'prop_type': None, 'side': 'either', 'minimum_raw_edge': .1,
            'minimum_model_probability': None, 'include_model_pass': True,
            'include_market_pass': True, 'ranking': 'raw_disagreement', 'game_window': None,
        }
        with patch.object(self.tools, 'get_top_opportunities',
                          wraps=self.tools.get_top_opportunities) as tool:
            self.run_chat(
                'Give me the strongest current model-vs-market disagreements and explain why.',
                request('get_top_opportunities', {
                    'limit': 6, 'prop_type': '', 'side': 'either', 'minimum_raw_edge': 10,
                    'minimum_model_probability': None, 'include_model_pass': True,
                    'include_market_pass': True, 'ranking': 'raw_disagreement', 'game_window': None,
                }),
                reply('The list is ranked by raw disagreement.'),
            )
        tool.assert_called_once_with(**expected)

    def test_top_six_today_query_defaults_and_normalizes_enum(self):
        arguments = {'game_window': 'TODAY'}
        expected = {
            'limit': 6, 'prop_type': None, 'side': None, 'minimum_raw_edge': None,
            'minimum_model_probability': None, 'include_model_pass': False,
            'include_market_pass': False, 'ranking': None, 'game_window': 'today',
        }
        with patch.object(self.tools, 'get_top_opportunities',
                          wraps=self.tools.get_top_opportunities) as tool:
            self.run_chat('Give me the top 6 props today.',
                          request('get_top_opportunities', arguments), reply('Here are the props.'))
        tool.assert_called_once_with(**expected)

    def test_strongest_no_side_query_normalizes_case(self):
        expected = {
            'limit': 6, 'prop_type': None, 'side': 'NO', 'minimum_raw_edge': None,
            'minimum_model_probability': None, 'include_model_pass': False,
            'include_market_pass': False, 'ranking': 'raw_disagreement', 'game_window': None,
        }
        with patch.object(self.tools, 'get_top_opportunities',
                          wraps=self.tools.get_top_opportunities) as tool:
            self.run_chat('Show me the strongest NO-side opportunities.',
                          request('get_top_opportunities', {
                              'side': 'no', 'ranking': 'RAW_DISAGREEMENT',
                          }), reply('The NO sides are ranked by disagreement.'))
        tool.assert_called_once_with(**expected)

    def test_assists_ten_percent_edge_query_coerces_percent(self):
        expected = {
            'limit': 6, 'prop_type': 'assists', 'side': None, 'minimum_raw_edge': .1,
            'minimum_model_probability': None, 'include_model_pass': False,
            'include_market_pass': False, 'ranking': None, 'game_window': None,
        }
        with patch.object(self.tools, 'get_top_opportunities',
                          wraps=self.tools.get_top_opportunities) as tool:
            self.run_chat('Only show assists with at least a 10% raw edge.',
                          request('get_top_opportunities', {
                              'prop_type': 'assists', 'minimum_raw_edge': 10,
                          }), reply('These assists meet the requested edge.'))
        tool.assert_called_once_with(**expected)

    def test_why_number_one_model_pass_uses_latest_ticker(self):
        self.chat.last_ranking = {
            'filters': {'ranking': 'raw_disagreement'},
            'ranked_tickers': [{'rank': 1, 'ticker': 'HARDEN', 'side': 'NO'}],
        }
        self.run_chat('Why is number 1 a MODEL_PASS?',
                      request('get_opportunity_details', {'ticker': 'HARDEN'}),
                      reply('The first entry is research-only because of its flags.'))
        self.assertIn('"rank": 1, "ticker": "HARDEN"',
                      self.client.responses.create.call_args.kwargs['instructions'])
        self.assertEqual(self.payload()['result']['ticker'], 'HARDEN')

    def test_prop_type_filtering(self):
        self.run_chat('Only show assists.', top(prop_type='assists'), reply('Only assists.'))
        self.assertEqual([item['ticker'] for item in self.payload()['results']], ['HARDEN'])

    def test_yes_no_filtering_uses_requested_side(self):
        for side, ticker in [('NO', 'CASTLE'), ('YES', 'HARDEN')]:
            with self.subTest(side=side):
                self.run_chat(f'Show {side} opportunities.', top(side=side), reply('Filtered.'))
                self.assertEqual([(r['ticker'], r['side']) for r in self.payload()['results']],
                                 [(ticker, side)])

    def test_opposite_side_does_not_inherit_candidate_status(self):
        self.run_chat('Include NO market passes.', top(side='NO', include_market_pass=True),
                      reply('Candidate and diagnostic pass.'))
        results = {r['ticker']: r for r in self.payload()['results']}
        self.assertEqual(results['HARDEN']['side_status'], 'MARKET_PASS')
        self.assertEqual(results['CASTLE']['side_status'], 'ACTIONABLE_CANDIDATE')

    def test_minimum_edge_and_model_probability(self):
        for filters in ({'minimum_raw_edge': .24}, {'minimum_model_probability': .78}):
            with self.subTest(filters=filters):
                self.run_chat('Apply the strict filter.', top(**filters), reply('One matches.'))
                self.assertEqual(len(self.payload()['results']), 1)

    def test_zero_candidates(self):
        self.scanner.return_value = dataset()
        output = self.run_chat('Are there any picks?', top(), reply('There are zero candidates.'))
        self.assertIn('0 candidate(s)', output)
        self.assertEqual(self.payload()['results'], [])

    def test_scoped_scan_counts_and_timestamp(self):
        clock = datetime(2026, 11, 23, 22, tzinfo=timezone.utc)
        self.tools.clock = lambda: clock
        self.harden['market']['game_date'] = '2026-11-23'
        self.castle['market']['game_date'] = '2026-11-24'
        self.scanner.return_value = dataset(self.harden, self.castle, at=clock)
        output = self.run_chat('How many props are mapped today?',
                               request('scan_today_markets', {'game_window': 'today'}),
                               reply('One prop is mapped today.'))
        self.assertEqual(self.payload()['mapped'], 1)
        self.assertEqual(self.payload()['markets_examined'], 2)
        self.assertIn(clock.isoformat(), output)

    def test_fewer_candidates_than_requested(self):
        output = self.run_chat('Find six.', top(), reply('Two candidates.'))
        self.assertEqual(len(self.payload()['results']), 2)
        self.assertIn('2 candidate(s)', output)

    def test_model_pass_explanation(self):
        self.castle['model']['risk_flags'] = ['TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED']
        output = self.run_chat('Show raw disagreements including passes.',
                               top(include_model_pass=True, include_market_pass=True,
                                   ranking='raw_disagreement'),
                               reply('Castle is research-only due to the unvalidated effect.'))
        self.assertIn('[MODEL_PASS]', output)
        self.assertIn('TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED', output)
        self.assertIn('research-only', output)
        self.assertEqual(self.payload()['matching_candidates'], 1)

    def test_pass_ranking_replaces_recommendation_wording(self):
        self.castle['model']['risk_flags'] = ['TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED']
        output = self.run_chat('Show raw gaps including passes.',
                               top(include_model_pass=True, ranking='raw_disagreement'),
                               reply('Castle has a recommended NO side.'))
        self.assertNotIn('recommended', output)
        self.assertIn('Research-only discrepancies', output)
        self.assertIn('No reliable numerical adjustment', output)

    def test_teammate_definition_uses_deterministic_meaning(self):
        output = self.run_chat('What does teammate availability effect unvalidated mean?',
                               request('explain_risk_flag',
                                       {'risk_flag': 'teammate availability effect unvalidated'}),
                               reply('Possible change in touches is interpretation.'))
        self.assertIn('No reliable numerical adjustment', self.payload()['meaning'])
        self.assertIn('interpretation', output)
        self.scanner.assert_not_called()

    def test_player_specific_question(self):
        self.run_chat('Why Harden assists?', request('analyze_player_prop', {
            'player': 'Harden', 'prop': 'assists', 'threshold': 8}), reply('The model projects 5.82.'))
        item, = self.payload()['results']
        self.assertEqual(item['projection'], 5.82)
        self.assertEqual(item['context']['reported_teammate_availability'],
                         [{'name': 'Fixture Teammate', 'status': 'Out'}])

    def test_compare_two_props(self):
        self.run_chat('Compare Harden assists and Castle PRA.',
                      request('analyze_player_prop', {'player': 'Harden', 'prop': 'assists',
                                                      'threshold': None}),
                      request('analyze_player_prop', {'player': 'Castle', 'prop': 'pra',
                                                      'threshold': None}, 'call_2'),
                      request('compare_props', {'tickers': ['HARDEN', 'CASTLE']}, 'call_3'),
                      reply('Harden and Castle comparison.'))
        self.assertEqual([r['ticker'] for r in self.payload()['results']], ['HARDEN', 'CASTLE'])
        self.scanner.assert_called_once()

    def test_follow_up_why_number_two(self):
        self.run_chat('Find the top two.', top(limit=2), reply('These two match.'))
        self.run_chat('Why number 2?', request('get_opportunity_details', {'ticker': 'CASTLE'}),
                      reply('The second entry is Castle.'))
        request_kwargs = self.client.responses.create.call_args.kwargs
        self.assertIn('"rank": 2, "ticker": "CASTLE"', request_kwargs['instructions'])
        self.assertIn('"limit": 2', request_kwargs['instructions'])
        self.assertEqual(self.payload()['result']['ticker'], 'CASTLE')
        self.scanner.assert_called_once()

    def test_missing_player(self):
        self.run_chat('Show missing player assists.', request('analyze_player_prop', {
            'player': 'Missing Player', 'prop': 'assists', 'threshold': None}), reply('Unavailable.'))
        self.assertIn('No unambiguous player', self.payload()['error'])

    def test_stale_scan_refreshed_and_failed_refresh_does_not_reuse(self):
        now = datetime.now(timezone.utc)
        self.tools.clock = lambda: now
        self.tools.snapshot = dataset(self.harden, at=now - timedelta(minutes=6))
        self.scanner.return_value = dataset(self.castle, at=now)
        self.run_chat('Refresh.', top(), reply('Refreshed.'))
        self.assertEqual([r['ticker'] for r in self.payload()['results']], ['CASTLE'])
        self.scanner.assert_called_once()
        self.tools.clock = lambda: now + timedelta(minutes=6)
        self.scanner.side_effect = RuntimeError('private exception')
        output = self.run_chat('Refresh again.', top(), reply('Current prices unavailable.'))
        self.assertIn(MARKET_UNAVAILABLE, output)
        self.assertNotIn('private exception', output)
        self.assertEqual(self.payload(), {'error': MARKET_UNAVAILABLE})

    def test_stale_quote_in_new_scan_is_not_returned(self):
        self.harden['market']['fetched_at'] = (datetime.now(timezone.utc) - timedelta(minutes=4)).isoformat()
        self.run_chat('Harden price?', request('get_opportunity_details', {'ticker': 'HARDEN'}),
                      reply('Quote unavailable.'))
        data = self.payload()
        self.assertEqual(data['scan']['coverage'], 'PARTIAL')
        self.assertNotIn('yes_ask', data['result'])
        self.assertNotIn('raw_yes_edge', data['result'])

    def test_partial_snapshot_reused_briefly_with_coverage_warning(self):
        now = datetime.now(timezone.utc)
        self.tools.clock = lambda: now
        self.scanner.return_value = dataset(self.harden, at=now, status='PARTIAL')
        self.run_chat('Show props.', top(), reply('Partial coverage.'))
        output = self.run_chat('Only assists.', top(prop_type='assists'), reply('Partial coverage.'))
        self.assertIn('partial coverage', output)
        self.scanner.assert_called_once()
        self.tools.clock = lambda: now + timedelta(seconds=61)
        self.run_chat('Refresh.', top(), reply('Partial coverage.'))
        self.assertEqual(self.scanner.call_count, 2)

    def test_missing_api_key(self):
        buffer = io.StringIO()
        with patch.dict('os.environ', clear=True), patch('ask_trader.dotenv_values', return_value={}), patch('ask_trader.OpenAI') as sdk:
            self.assertEqual(main(output=lambda message: print(message, file=buffer)), 1)
            sdk.assert_not_called()
        self.assertEqual(buffer.getvalue().strip(), MISSING_KEY)

    def test_api_failure_suppresses_sensitive_error(self):
        output = self.run_chat('Any props?', RuntimeError('secret-configured-key'))
        self.assertEqual(output, UNAVAILABLE)

    def test_malformed_args(self):
        for raw in ('{', '[]', '{"extra":true}', '{"ticker":4}'):
            with self.subTest(raw=raw):
                self.run_chat('What about this ticker?',
                               request('get_opportunity_details', raw), reply('Please clarify.'))
                payload = self.payload()
                self.assertIn('Malformed tool arguments:', payload['error'])
                self.assertIn('expected_schema', payload)
        self.scanner.assert_not_called()

    def test_malformed_arguments_get_one_schema_guided_retry(self):
        self.run_chat(
            'Show the strongest NO-side opportunities.',
            request('get_top_opportunities', {'side': 'MAYBE'}),
            request('get_top_opportunities', {'side': 'NO'}),
            reply('Here are the valid NO-side results.'),
        )
        self.assertEqual(self.client.responses.create.call_count, 3)
        retry_input = self.client.responses.create.call_args_list[1].kwargs['input']
        feedback = json.loads([
            item['output'] for item in retry_input if item.get('type') == 'function_call_output'
        ][-1])
        self.assertIn('side must be one of YES, NO, either, or null', feedback['error'])
        self.assertIn('side', feedback['expected_schema']['properties'])
        self.assertEqual(feedback['defaults_for_omitted_arguments']['limit'], 6)
        self.assertEqual(self.payload()['results'][0]['side'], 'NO')

    def test_malformed_arguments_fail_after_only_one_retry(self):
        output = self.run_chat(
            'Show the strongest NO-side opportunities.',
            request('get_top_opportunities', {'side': 'MAYBE'}),
            request('get_top_opportunities', {'side': 'UNKNOWN'}),
        )
        self.assertIn('Malformed tool arguments:', output)
        self.assertEqual(self.client.responses.create.call_count, 2)
        self.scanner.assert_not_called()

    def test_unsupported_tool_and_no_execution_exposure(self):
        names = {tool['name'] for tool in TOOLS}
        self.assertEqual(len(names), 8)
        self.assertFalse(names & {'place_order', 'buy', 'sell', 'cancel_order', 'trade'})
        self.run_chat('Place an order.', request('place_order', {}), reply('Order placement unavailable.'))
        self.assertEqual(self.payload(), {'error': 'Unsupported tool call.'})
        self.scanner.assert_not_called()

    def test_terminal_and_request_redact_configured_secret(self):
        output = self.run_chat('Value secret-configured-key',
                               request('get_model_status', '{"extra":"secret-configured-key"}'),
                               reply('A secret-configured-key\x1b[0m'))
        self.assertNotIn('secret-configured-key', repr(self.client.responses.create.call_args_list))
        self.assertNotIn('secret-configured-key', output)
        self.assertNotIn('\x1b', output)

    def test_session_context_is_capped(self):
        for _ in range(5):
            self.run_chat('Explain a risk.', request('explain_risk_flag', {'risk_flag': 'PLAYER_OUT'}),
                          reply('Recorded availability lists player as out.'))
        self.assertEqual(len(self.chat.history), 6)
        self.assertEqual(self.chat.request_count, 10)


class IsolationTests(unittest.TestCase):
    def test_scanner_can_write_only_to_temporary_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / 'production.sqlite'
            with sqlite3.connect(database) as conn:
                conn.execute('CREATE TABLE example (value INTEGER)')
                conn.execute('INSERT INTO example VALUES (1)')
            before = database.read_bytes()

            def scanner(config, _settings):
                self.assertNotEqual(config['database'], str(database))
                with sqlite3.connect(config['database']) as conn:
                    self.assertEqual(conn.execute('SELECT value FROM example').fetchone(), (1,))
                    conn.execute('INSERT INTO example VALUES (2)')
                print('credential-like upstream diagnostics')
                return config['database'], []

            with patch('trader_chat_tools.scan', side_effect=scanner):
                snapshot, _ = isolated_scan({'database': str(database)}, {})
            self.assertFalse(Path(snapshot).exists())
            self.assertEqual(database.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
