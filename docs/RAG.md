# Project knowledge retrieval

NBA Trader uses local retrieval-augmented generation for reviewed methodology
and research. It splits seven approved Markdown files into short
heading-aware passages, builds sparse TF-IDF vectors, and ranks passages
by cosine similarity and minimum term overlap. At most three excerpts enter
an OpenAI tool response. The terminal identifies the file, section and line
of retrieved passages. A weak or unrelated match produces no evidence.

## Build and demonstrate

```sh
.venv/bin/python -m nba_platform.rag update
.venv/bin/python -m nba_platform.rag search "unvalidated teammate availability historical pregame evidence"
.venv/bin/python ask_trader.py
```

In chat, ask “Why is teammate availability effect unvalidated? Use the V1.1
research.” For a mixed example, ask “Explain the strongest current MODEL_PASS
using the current market and our research.” The model can call a live tool and
the knowledge search in the same turn. Current prices, projections, status,
and registry facts always come from the live tools. Citations identify retrieved
project knowledge. Any plausible but unvalidated interpretation should be labeled.

## What is indexed

- `docs/ARCHITECTURE.md`
- `docs/MODELING.md`
- `docs/KALSHI_INTEGRATION.md`
- `docs/OPENAI_CHAT_INTERFACE.md`
- `docs/v1_1/AUDIT.md`
- `docs/v1_1/FEATURE_STATUS.md`
- `docs/v1_1/REPORT.md`

The explicit allowlist lives in `nba_platform/rag/index.py`. Files must remain
inside the project, fit the size limit, and pass credential and contact-pattern
checks. The chat guide's named-player example section is excluded. Review the
contents of any newly approved document before adding it.
The builder records SHA-256 hashes and an index format version. It skips
unchanged builds and atomically replaces the Git-ignored
`.nba-rag/index.json` when sources change. Run `update` after editing approved
documentation or switching to a fresh checkout.

The local vector store needs no hosted store ID, upload, or API key. The chat
uses the official OpenAI Responses API to synthesize answers. It sends only
selected passages when knowledge retrieval is requested, along with its usual
question and tool evidence. A missing or invalid index produces a safe message
and leaves live tools available. Lexical retrieval can miss paraphrases. Try
terms from the project such as “structural chain,” “pregame availability,”
or “V3 points benchmark.”
