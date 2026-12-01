"""Build and search a small, versioned sparse TF-IDF index."""

from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from nba_platform.config import ROOT

APPROVED = (
    'docs/ARCHITECTURE.md',
    'docs/MODELING.md',
    'docs/KALSHI_INTEGRATION.md',
    'docs/OPENAI_CHAT_INTERFACE.md',
    'docs/v1_1/AUDIT.md',
    'docs/v1_1/FEATURE_STATUS.md',
    'docs/v1_1/REPORT.md',
)
INDEX_PATH = ROOT / '.nba-rag' / 'index.json'
VERSION = 3
STOP = set('a about an and are as at be by did do does for from how i in is it of on or our that the '
           'their this to was mean keep still decide yet we what when where which who why with would you current nba trader project'.split())
SECRET = re.compile(
    r'-----BEGIN [^-\r\n]*PRIVATE KEY-----|\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}'
    r'|\b(?:OPENAI_API_KEY|BALLDONTLIE_API_KEY|KALSHI_API_KEY(?:_ID)?)\s*[:=]\s*["\x27]?[\w.-]{12,}'
    r'|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b',
    re.I,
)
HEADING = re.compile(r'^#{1,6}\s+(.+)$')


def terms(text):
    return [word for word in re.findall(r'[a-z0-9]+(?:\.[0-9]+)?', text.casefold())
            if len(word) > 1 and word not in STOP]


def read_documents(root):
    docs = {}
    root = root.resolve()
    for name in APPROVED:
        path = root / name
        if path.resolve() != path or not path.is_file() or path.stat().st_size > 120_000:
            raise ValueError('An approved source failed the local file safety checks.')
        raw = path.read_bytes()
        content = raw.decode('utf-8')
        if SECRET.search(content):
            raise ValueError('An approved source contains credential-like or contact information.')
        docs[name] = (sha256(raw).hexdigest(), content)
    return docs


def passages(source, text):
    title, heading = source, ''
    start = 1
    block = []

    def flush():
        excerpt = '\n'.join(block).strip()
        # This section contains named player examples rather than methodology.
        if excerpt and (source, heading) != ('docs/OPENAI_CHAT_INTERFACE.md', 'Asking questions'):
            return {'source': source, 'title': title, 'section': heading or title,
                    'line': start, 'excerpt': excerpt}

    for number, line in enumerate(text.splitlines(), 1):
        match = HEADING.match(line)
        if match or sum(map(len, block)) + len(line) > 1650:
            if item := flush():
                yield item
            block = []
            start = number
        if match:
            heading = match[1]
            if line.startswith('# '):
                title = heading
        else:
            if not block:
                start = number
            block.append(line[:1650])
    if item := flush():
        yield item


def load(path):
    with path.open(encoding='utf-8') as file:
        return json.load(file)


def unit_vector(counts, idf):
    weights = {word: (1 + math.log(count)) * idf[word] for word, count in counts.items() if word in idf}
    norm = math.sqrt(sum(weight ** 2 for weight in weights.values()))
    return {word: weight / norm for word, weight in weights.items()} if norm else {}


def build_index(root=ROOT, path=INDEX_PATH):
    docs = read_documents(root)
    hashes = {name: digest for name, (digest, _) in docs.items()}
    try:
        existing = load(path)
    except (OSError, ValueError):
        existing = {}
    if (isinstance(existing, dict) and existing.get('version') == VERSION
            and existing.get('hashes') == hashes and existing.get('chunks') and existing.get('idf')):
        return False, len(existing['chunks'])

    chunks = [chunk for name, (_, content) in docs.items() for chunk in passages(name, content)]
    counts = [Counter(terms(chunk['title'] + ' ' + chunk['section'] + ' ' + chunk['excerpt']))
              for chunk in chunks]
    document_frequency = Counter(word for count in counts for word in count)
    idf = {word: 1 + math.log((1 + len(chunks)) / (1 + freq)) for word, freq in document_frequency.items()}
    for chunk, count in zip(chunks, counts):
        chunk['vector'] = unit_vector(count, idf)
    state = {'version': VERSION, 'hashes': hashes, 'idf': idf, 'chunks': chunks}
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(state, file, ensure_ascii=False)
            file.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    return True, len(chunks)


class ProjectKnowledge:
    def __init__(self, path=INDEX_PATH):
        self.path = path

    def search(self, query):
        try:
            index = load(self.path)
            if index['version'] != VERSION or set(index['hashes']) != set(APPROVED):
                raise ValueError
            return self._search(index, query)
        except FileNotFoundError:
            return {'error': 'Project knowledge index is missing. Run python -m nba_platform.rag update.'}
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return {'error': 'Project knowledge index is unavailable. Run python -m nba_platform.rag update.'}

    @staticmethod
    def _search(index, query):
        query_words = Counter(terms(query[:500]))
        vector = unit_vector(query_words, index['idf'])
        ranked = []
        for chunk in index['chunks']:
            if chunk['source'] not in APPROVED or SECRET.search(chunk['excerpt']):
                continue
            overlap = vector.keys() & chunk['vector'].keys()
            score = sum(vector[word] * chunk['vector'][word] for word in overlap)
            if score >= .105 and len(overlap) >= min(2, len(query_words)):
                ranked.append((score, chunk))
        ranked.sort(key=lambda pair: -pair[0])
        return {'evidence_type': 'retrieved_project_knowledge', 'matches': [
            {key: chunk[key] for key in ('source', 'title', 'section', 'line', 'excerpt')}
            for _, chunk in ranked[:3]
        ]}
