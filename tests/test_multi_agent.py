import json
import unittest
from unittest.mock import Mock

from ask_trader import Chat
from nba_multi_agent import (
    has_unsupported_number, makes_unsupported_profit_claim, route_agents, scoped_evidence,
)
from test_openai_chat import contract, reply, request


def ranking(status='MODEL_PASS'):
    row = {
        **{key: value for key, value in contract(risks=['TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED'])['market'].items()
           if key in ('ticker', 'player_name', 'prop_type', 'operator', 'integer_threshold',
                      'yes_ask', 'no_ask', 'yes_bid', 'no_bid', 'status', 'fetched_at', 'close_time',
                      'mapping_status', 'mapping_reason')},
        'rank': 1,
        'side': 'NO',
        'ask': .45,
        'raw_edge': .34,
        'best_raw_edge': .34,
        'best_side': 'NO',
        'model_probability': .79,
        'projection': 5.82,
        'model_yes_probability': .21,
        'model_no_probability': .79,
        'model_version': 'production-fixture',
        'model_status': 'VALIDATED',
        'probability_basis': 'conditional_on_playing',
        'model_as_of': '2026-12-01',
        'expected_minutes': 34,
        'calibration': {'ece': .03},
        'model_risk_flags': ['TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED'],
        'raw_yes_edge': -.34,
        'raw_no_edge': .34,
        'side_status': status,
        'comparison_status': status,
        'comparison_reasons': ['TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED'],
    }
    return {
        'scan': {'completed_at': '2026-12-01T00:00:00+00:00', 'coverage': 'COMPLETE'},
        'matching_candidates': 0,
        'results': [row],
    }


class RoutingTests(unittest.TestCase):
    def test_routes_simple_and_combined_questions(self):
        cases = {
            'What does the model say about the top points opportunity?': ['model'],
            'What is the current Kalshi ask?': ['market'],
            'Why was this a MODEL_PASS?': ['risk'],
            'What did the V1.1 research find?': ['research'],
            "Why don't we trust teammate availability?": ['risk', 'research'],
            'Give me the strongest current model-vs-market disagreement and explain why.':
                ['model', 'market', 'risk', 'research'],
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                self.assertEqual(route_agents(question), expected)

    def test_specialist_evidence_is_field_isolated(self):
        results = [
            ('get_top_opportunities', ranking()),
            ('search_project_knowledge', {'matches': [{
                'source': 'docs/v1_1/REPORT.md', 'title': 'Validation',
                'section': 'Coverage', 'line': 376, 'excerpt': 'Historical coverage was limited.',
            }]}),
        ]
        model = scoped_evidence('model', results)
        market = scoped_evidence('market', results)
        risk = scoped_evidence('risk', results)
        research = scoped_evidence('research', results)
        self.assertIn('projection', json.dumps(model))
        self.assertNotIn('yes_ask', json.dumps(model))
        self.assertNotIn('MODEL_PASS', json.dumps(model))
        self.assertIn('raw_edge', json.dumps(market))
        self.assertNotIn('model_yes_probability', json.dumps(market))
        self.assertNotIn('MODEL_PASS', json.dumps(market))
        self.assertIn('MODEL_PASS', json.dumps(risk))
        self.assertNotIn('projection', json.dumps(risk))
        self.assertNotIn('yes_ask', json.dumps(risk))
        self.assertIn('REPORT.md', json.dumps(research))
        self.assertNotIn('projection', json.dumps(research))
        self.assertNotIn('yes_ask', json.dumps(research))

    def test_numeric_claim_must_be_grounded_in_agent_evidence(self):
        self.assertTrue(has_unsupported_number(
            'The projection is 99 points.', {'records': [{'projection': 5.82}]},
        ))
        self.assertFalse(has_unsupported_number(
            'The model probability is 79%.', {'records': [{'probability': .79}]},
        ))
        self.assertTrue(has_unsupported_number(
            'The market gap is 50%.', {'records': [{'raw_edge': .12}]},
        ))
        self.assertTrue(makes_unsupported_profit_claim(
            'The raw gap makes this profitable.', {'records': [{'raw_edge': .12}]},
        ))
        self.assertFalse(makes_unsupported_profit_claim(
            'The raw gap does not establish profit.', {'records': [{'raw_edge': .12}]},
        ))


class MultiAgentChatTests(unittest.TestCase):
    def make_chat(self, responses, knowledge=None, result=None):
        client = Mock()
        client.responses.create.side_effect = responses
        tools = Mock()
        tools.get_top_opportunities.return_value = result or ranking()
        tools.get_opportunity_details.return_value = {'result': ranking()['results'][0]}
        chat = Chat(client, tools, knowledge=knowledge, agents=True)
        return chat, client, tools

    def test_combined_question_runs_four_scoped_agents_and_rag(self):
        research = {'matches': [{
            'source': 'docs/v1_1/REPORT.md', 'title': 'V1.1',
            'section': 'Coverage', 'line': 376,
            'excerpt': 'Historical pregame availability coverage was insufficient.',
        }]}
        knowledge = Mock()
        knowledge.search.return_value = research
        responses = [
            request('get_top_opportunities', {'ranking': 'raw_disagreement',
                                              'include_model_pass': True}),
            request('search_project_knowledge', {'query': 'teammate availability validation'}, 'rag'),
            reply('The model projection is 5.82 and NO probability is 79%.'),
            reply('NO ask is 45 cents; raw gap is 34 percentage points.'),
            reply('The current system status is MODEL_PASS due to the supplied flag.'),
            reply('The V1.1 report describes limited historical coverage.'),
            reply('The discrepancy is substantial, but the result remains MODEL_PASS.'),
        ]
        chat, client, tools = self.make_chat(responses, knowledge)
        answer = chat.answer('Give me the strongest current model-vs-market disagreement and explain why.')
        self.assertEqual(chat.last_agents_invoked, [
            'Model Analyst', 'Market Analyst', 'Risk Analyst', 'Research Agent',
        ])
        self.assertIn('Agents invoked: Model Analyst, Market Analyst, Risk Analyst, Research Agent', answer)
        self.assertIn('docs/v1_1/REPORT.md:376', answer)
        self.assertIn('MODEL_PASS', answer)
        self.assertEqual(client.responses.create.call_count, 7)
        tools.begin_turn.assert_called_once()
        self.assertEqual(tools.get_top_opportunities.call_count, 1)

        model_input = json.loads(client.responses.create.call_args_list[2].kwargs['input'][0]['content'])
        market_input = json.loads(client.responses.create.call_args_list[3].kwargs['input'][0]['content'])
        risk_input = json.loads(client.responses.create.call_args_list[4].kwargs['input'][0]['content'])
        research_input = json.loads(client.responses.create.call_args_list[5].kwargs['input'][0]['content'])
        self.assertNotIn('yes_ask', json.dumps(model_input))
        self.assertNotIn('model_yes_probability', json.dumps(market_input))
        self.assertNotIn('projection', json.dumps(risk_input))
        self.assertNotIn('yes_ask', json.dumps(risk_input))
        self.assertNotIn('projection', json.dumps(research_input))

    def test_model_only_question_calls_only_model_specialist(self):
        chat, client, tools = self.make_chat([
            request('get_top_opportunities', {'prop_type': 'points'}),
            reply('Evidence collection complete.'),
            reply('The production model projection is 5.82.'),
            reply('The model projection is 5.82; no market comparison was requested.'),
        ])
        answer = chat.answer('What does the model say about the top points opportunity?')
        self.assertEqual(chat.last_agents_invoked, ['Model Analyst'])
        self.assertEqual(client.responses.create.call_count, 4)
        self.assertNotIn('Market Analyst', answer)
        self.assertEqual(tools.get_top_opportunities.call_count, 1)

    def test_missing_evidence_is_explicit_and_never_filled_in(self):
        chat, client, _ = self.make_chat([
            request('get_top_opportunities', {'prop_type': 'points'}),
            reply('Evidence collection complete.'),
            reply('There is no model evidence for this player.'),
            reply('No model evidence was available, so no projection is stated.'),
        ], result={'error': 'No unambiguous player prop was found.'})
        answer = chat.answer('What does the model predict for Unknown Player points?')
        self.assertEqual(chat.last_agents_invoked, ['Model Analyst'])
        sent = json.loads(client.responses.create.call_args_list[2].kwargs['input'][0]['content'])
        self.assertTrue(sent['evidence']['missing_evidence'])
        self.assertIn('no projection is stated', answer)

    def test_unsupported_specialist_numbers_are_withheld(self):
        chat, client, _ = self.make_chat([
            request('get_top_opportunities', {'prop_type': 'points'}),
            reply('Evidence collection complete.'),
            reply('The projection is 99 points.'),
            reply('The specialist numeric claim was withheld.'),
        ])
        answer = chat.answer('What does the model predict for the top points opportunity?')
        self.assertNotIn('99 points', answer)
        final_input = json.loads(client.responses.create.call_args_list[-1].kwargs['input'][0]['content'])
        self.assertIn('numeric claim absent from its evidence', json.dumps(final_input))

    def test_agent_prompts_and_terminal_output_redact_configured_secrets(self):
        secret = 'secret-configured-key'
        result = ranking()
        result['results'][0]['player_name'] = secret
        chat, client, tools = self.make_chat([
            request('get_top_opportunities', {'prop_type': 'points'}),
            reply('Evidence collection complete.'),
            reply(f'The production model is available for {secret}.'),
            reply(f'The model evidence is available. {secret}'),
        ], result=result)
        chat.secrets = (secret,)
        answer = chat.answer('What does the model say about the top points opportunity?')
        self.assertNotIn(secret, answer)
        self.assertNotIn(secret, repr(client.responses.create.call_args_list))
        self.assertNotIn(secret, repr(tools.get_top_opportunities.call_args))

    def test_synthesis_cannot_promote_model_pass(self):
        chat, _, _ = self.make_chat([
            request('get_top_opportunities', {'include_model_pass': True}),
            reply('Evidence collection complete.'),
            reply('The model signal is 5.82.'),
            reply('The raw gap is .34.'),
            reply('NBA Trader status is MODEL_PASS.'),
            reply('Research evidence is unavailable.'),
            reply('This is an actionable candidate.'),
        ])
        answer = chat.answer('Give me the strongest current model-vs-market disagreement and explain why.')
        self.assertIn('conflicted with the system classification', answer)
        self.assertIn('MODEL_PASS', answer)
        self.assertNotIn('actionable candidate', answer.lower())

    def test_follow_up_retains_ranking_identity_for_orchestrator(self):
        chat, client, _ = self.make_chat([
            request('get_top_opportunities', {'limit': 2}),
            reply('Evidence collection complete.'),
            reply('The model projection is 5.82.'),
            reply('The projection is 5.82.'),
            request('get_opportunity_details', {'ticker': 'HARDEN'}),
            reply('Evidence collection complete.'),
            reply('The market remains MODEL_PASS because of its status.'),
            reply('The status remains MODEL_PASS.'),
        ])
        chat.answer('What does the model say about the top points opportunity?')
        chat.answer('Why is number 1 a MODEL_PASS?')
        second_orchestrator = client.responses.create.call_args_list[4].kwargs
        self.assertIn('HARDEN', second_orchestrator['instructions'])
        self.assertEqual(chat.last_agents_invoked, ['Risk Analyst'])


if __name__ == '__main__':
    unittest.main()
