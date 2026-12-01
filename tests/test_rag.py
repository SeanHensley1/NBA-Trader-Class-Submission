import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from ask_trader import Chat, UNAVAILABLE
from nba_platform.config import ROOT
from nba_platform.rag.index import APPROVED, ProjectKnowledge, build_index, load
from test_openai_chat import reply, request


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / 'index.json'
        for name in APPROVED:
            destination = self.root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes((ROOT / name).read_bytes())

    def test_relevant_research(self):
        build_index(self.root, self.path)
        hits = ProjectKnowledge(self.path).search('unvalidated teammate availability historical pregame evidence')['matches']
        self.assertTrue(any(hit['source'] == 'docs/v1_1/FEATURE_STATUS.md' for hit in hits))
        self.assertTrue(any('historical pregame availability' in hit['excerpt'] for hit in hits))

    def test_irrelevant_returns_no_passages(self):
        build_index(self.root, self.path)
        self.assertEqual(ProjectKnowledge(self.path).search('quantum banana protocols')['matches'], [])

    def test_source_identification(self):
        build_index(self.root, self.path)
        hit = ProjectKnowledge(self.path).search('direct V3 points benchmark')['matches'][0]
        self.assertIn(hit['source'], APPROVED)
        self.assertGreater(hit['line'], 0)
        self.assertTrue(hit['section'])

    def test_secret_files_excluded(self):
        for file in ('.env', 'private.pem', 'nba_trader.db', 'docs/extra.md'):
            (self.root / file).write_text('synthetic forbidden material')
        build_index(self.root, self.path)
        self.assertEqual(set(load(self.path)['hashes']), set(APPROVED))
        self.assertNotIn('synthetic forbidden material', self.path.read_text())
        self.assertFalse(any(chunk['source'] == 'docs/OPENAI_CHAT_INTERFACE.md'
                             and chunk['section'] == 'Asking questions'
                             for chunk in load(self.path)['chunks']))

    def test_credentials_in_approved_document_rejected(self):
        (self.root / APPROVED[0]).write_text('-----BEGIN PRIVATE KEY-----')
        with self.assertRaises(ValueError):
            build_index(self.root, self.path)
        self.assertFalse(self.path.exists())

    def test_unchanged_documents_do_not_rebuild(self):
        changed, count = build_index(self.root, self.path)
        mtime = self.path.stat().st_mtime_ns
        self.assertTrue(changed)
        self.assertEqual(build_index(self.root, self.path), (False, count))
        self.assertEqual(self.path.stat().st_mtime_ns, mtime)
        (self.root / APPROVED[0]).write_text('# Updated\nFresh architecture content.')
        self.assertTrue(build_index(self.root, self.path)[0])

    def test_missing_and_corrupt_vector_index(self):
        self.assertIn('missing', ProjectKnowledge(self.path).search('model')['error'])
        self.path.write_text('broken')
        self.assertIn('unavailable', ProjectKnowledge(self.path).search('model')['error'])


class RetrievalChatTests(unittest.TestCase):
    def test_live_data_priority_and_citations_in_combined_turn(self):
        live = Mock()
        live.get_opportunity_details.return_value = {'result': {'no_ask': .41}}
        knowledge = Mock()
        knowledge.search.return_value = {'matches': [{
            'source': 'docs/MODELING.md', 'line': 12, 'section': 'Example',
            'excerpt': 'Historical example had a NO ask of 62 cents.',
        }]}
        client = Mock()
        client.responses.create.side_effect = [
            request('get_opportunity_details', {'ticker': 'EXAMPLE'}),
            request('search_project_knowledge', {'query': 'risk methodology'}, 'call_2'),
            reply('Live NO ask is 41 cents. The old quote is historical evidence.'),
        ]
        answer = Chat(client, live, knowledge=knowledge).answer('Explain the current pass and our research.')
        self.assertIn('41 cents', answer)
        self.assertIn('docs/MODELING.md:12', answer)
        self.assertIn('Live tools', client.responses.create.call_args.kwargs['instructions'])
        payloads = [json.loads(m['output']) for m in client.responses.create.call_args.kwargs['input']
                    if m.get('type') == 'function_call_output']
        self.assertEqual(payloads[0]['result']['no_ask'], .41)
        self.assertIn('Historical', payloads[1]['matches'][0]['excerpt'])

    def test_retrieval_exception_is_safe(self):
        knowledge = Mock()
        knowledge.search.side_effect = RuntimeError('private diagnostics')
        client = Mock()
        client.responses.create.side_effect = [
            request('search_project_knowledge', {'query': 'research'}), reply('Unsupported speculation.')
        ]
        self.assertEqual(Chat(client, Mock(), knowledge=knowledge).answer('Research?'),
                         'Project knowledge is unavailable.')

    def test_openai_failure_is_safe_with_knowledge_enabled(self):
        client = Mock()
        client.responses.create.side_effect = RuntimeError('private diagnostics')
        self.assertEqual(Chat(client, Mock(), knowledge=Mock()).answer('Research?'), UNAVAILABLE)

    def test_empty_retrieval_is_visible_alongside_live_evidence(self):
        live = Mock()
        live.get_opportunity_details.return_value = {'result': {'no_ask': .41}}
        knowledge = Mock()
        knowledge.search.return_value = {'matches': []}
        client = Mock()
        client.responses.create.side_effect = [
            request('get_opportunity_details', {'ticker': 'EXAMPLE'}),
            request('search_project_knowledge', {'query': 'unknown research'}, 'call_2'),
            reply('The live NO ask is 41 cents.'),
        ]
        answer = Chat(client, live, knowledge=knowledge).answer('Explain the contract and research.')
        self.assertIn('41 cents', answer)
        self.assertIn('No relevant project documentation was retrieved', answer)
