import asyncio
from datetime import timedelta
import importlib.util
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from test_openai_chat import contract, dataset, reply, request

HAS_MCP = importlib.util.find_spec('mcp') is not None
if HAS_MCP:
    from mcp.shared.memory import create_connected_server_and_client_session
    from trader_mcp import create_server
    from trader_mcp_client import MCPTraderTools, connect_local

from ask_trader import Chat
from nba_platform.rag.index import ProjectKnowledge
from nba_platform.bootstrap import create_database
from nba_platform.config import load_config
from trader_chat_tools import TraderTools
from trader_tool_contracts import TOOL_PROPERTIES


@unittest.skipUnless(HAS_MCP, 'Run in the optional Python 3.11+ MCP environment.')
class MCPTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        scanner = Mock(return_value=dataset(
            contract(), contract('CASTLE', 'Stephon Castle', 'pra', .21, .46, .56)
        ))
        tools = TraderTools({'timezone': 'America/Los_Angeles'},
                            {'max_quote_age_seconds': 300, 'minimum_raw_edge': .1}, scanner=scanner)
        ready = asyncio.get_running_loop().create_future()
        stop = asyncio.Event()

        async def serve():
            async with create_connected_server_and_client_session(
                create_server(tools), read_timeout_seconds=timedelta(seconds=10)
            ) as session:
                ready.set_result(session)
                await stop.wait()

        task = asyncio.create_task(serve())

        async def cleanup():
            stop.set()
            await task

        self.addAsyncCleanup(cleanup)
        self.session = await asyncio.wait_for(ready, 10)

    async def call(self, name, args=None):
        return await self.session.call_tool(name, args or {})

    async def test_stdio_server_starts_and_model_status_is_structured(self):
        with TemporaryDirectory() as directory:
            cfg = dict(load_config(), database=str(Path(directory)/'demo.sqlite'))
            create_database(cfg, demo=True)
            config_path = Path(directory)/'config.json'
            config_path.write_text(json.dumps(cfg))
            with patch.dict(os.environ, {'NBA_CONFIG': str(config_path)}):
                async with connect_local() as session:
                    status = await session.call_tool('get_model_status')
            self.assertFalse(status.isError)
            self.assertTrue(status.structuredContent['active_prop_models'])
            self.assertIn('enabled_props', status.structuredContent)
            self.assertIsInstance(status.structuredContent['source_freshness'], list)

    async def test_tool_list_and_read_only_annotations(self):
        tools = (await self.session.list_tools()).tools
        self.assertEqual(len(tools), 8)
        self.assertEqual({tool.name for tool in tools}, set(TOOL_PROPERTIES))
        self.assertTrue(all(tool.annotations.readOnlyHint is True for tool in tools))
        self.assertFalse(any(tool.annotations.destructiveHint for tool in tools))

    async def test_discovery_schema_has_required_and_optional_fields(self):
        schema = {tool.name: tool.inputSchema for tool in (await self.session.list_tools()).tools}
        self.assertEqual(schema['analyze_player_prop']['required'], ['player', 'prop'])
        self.assertEqual(schema['get_top_opportunities']['properties']['limit']['default'], 6)
        self.assertFalse(schema['get_top_opportunities']['additionalProperties'])

    async def test_invalid_arguments_fail_safely(self):
        for name, args in [
            ('get_top_opportunities', {'side': 'INVALID'}),
            ('get_top_opportunities', {'limit': True}),
            ('get_top_opportunities', {'minimum_raw_edge': 101}),
            ('get_top_opportunities', {'unexpected': 'ignored credential'}),
            ('compare_props', {'tickers': ['HARDEN']}),
            ('analyze_player_prop', {'player': 'Harden'}),
        ]:
            with self.subTest(name=name, args=args):
                result = await self.call(name, args)
                self.assertTrue(result.isError)
                self.assertIn('Malformed tool arguments:', result.structuredContent['error'])

    async def test_prop_side_and_edge_filtering(self):
        result = await self.call('get_top_opportunities',
                                 {'prop_type': 'pra', 'side': 'NO', 'minimum_raw_edge': .20})
        self.assertFalse(result.isError)
        self.assertEqual([(row['ticker'], row['side']) for row in result.structuredContent['results']],
                         [('CASTLE', 'NO')])

    async def test_omitted_defaults_percentages_and_case_are_normalized(self):
        result = await self.call('get_top_opportunities', {
            'limit': '6', 'side': 'no', 'minimum_raw_edge': '10%',
        })
        self.assertFalse(result.isError)
        self.assertEqual([(row['ticker'], row['side']) for row in result.structuredContent['results']],
                         [('CASTLE', 'NO')])

    async def test_risk_and_json_serialization(self):
        result = await self.call('explain_risk_flag',
                                 {'risk_flag': 'TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED'})
        self.assertIn('No reliable numerical adjustment', result.structuredContent['meaning'])
        self.assertEqual(json.loads(json.dumps(result.structuredContent)), result.structuredContent)

    async def test_invalid_player_and_market_return_safe_domain_error(self):
        result = await self.call('analyze_player_prop', {'player': 'Unknown Player', 'prop': 'assists'})
        self.assertIn('No unambiguous player', result.structuredContent['error'])
        result = await self.call('get_opportunity_details', {'ticker': 'UNKNOWN'})
        self.assertIn('not found', result.structuredContent['error'])

    async def test_compare_without_raw_or_secret_fields(self):
        result = await self.call('compare_props', {'tickers': ['HARDEN', 'CASTLE']})
        payload = result.structuredContent
        self.assertEqual(len(payload['results']), 2)
        for excluded in ('never-upload-raw-data', 'private-diagnostic', 'api_key', 'private_key'):
            self.assertNotIn(excluded, json.dumps(payload).lower())

    async def test_trade_tool_rejected(self):
        result = await self.call('place_order')
        self.assertTrue(result.isError)
        self.assertIn('Unsupported', result.structuredContent['error'])

    async def test_live_mcp_and_retrieval_in_same_chat_turn(self):
        client = Mock()
        client.responses.create.side_effect = [
            request('get_opportunity_details', {'ticker': 'HARDEN'}),
            request('search_project_knowledge', {'query': 'teammate availability'}, 'call_2'),
            reply('The active quote is live. Project research explains the availability caveat.'),
        ]
        knowledge = Mock(spec=ProjectKnowledge)
        knowledge.search.return_value = {'matches': [
            {'source': 'docs/v1_1/REPORT.md', 'line': 376, 'section': 'Coverage',
             'excerpt': 'Historical evidence limits the interpretation.'}
        ]}
        proxy = MCPTraderTools(self.session, asyncio.get_running_loop())
        chat = Chat(client, proxy, knowledge=knowledge)
        answer = await asyncio.to_thread(chat.answer, 'Explain Harden and the project research.')
        self.assertIn('docs/v1_1/REPORT.md:376', answer)
        messages = client.responses.create.call_args.kwargs['input']
        outputs = [json.loads(item['output']) for item in messages if item.get('type') == 'function_call_output']
        self.assertEqual(outputs[0]['result']['ticker'], 'HARDEN')
        self.assertEqual(outputs[1]['matches'][0]['source'], 'docs/v1_1/REPORT.md')

    async def test_multi_agent_mode_uses_existing_read_only_mcp_tools(self):
        client = Mock()
        client.responses.create.side_effect = [
            request('get_top_opportunities', {}),
            reply('Evidence collection complete.'),
            reply('The supplied production model evidence is available.'),
            reply('The model evidence is available without a market conclusion.'),
        ]
        proxy = MCPTraderTools(self.session, asyncio.get_running_loop())
        chat = Chat(client, proxy, agents=True)
        answer = await asyncio.to_thread(
            chat.answer, 'What does the model say about the top points opportunity?',
        )
        self.assertIn('Agents invoked: Model Analyst', answer)
        self.assertNotIn('Market Analyst', answer)
        self.assertEqual(len((await self.session.list_tools()).tools), 8)
