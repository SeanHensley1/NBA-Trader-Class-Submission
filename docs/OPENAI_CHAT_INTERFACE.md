# NBA Trader AI

Run from the project root.

```sh
.venv/bin/python ask_trader.py
```

The chat requires the official OpenAI Python SDK from `requirements.txt` and
`OPENAI_API_KEY` in the project’s ignored `.env`. Set `OPENAI_MODEL` in the
environment or `.env` to select a Responses API model that supports strict
function calling. The default is `gpt-4.1-mini`. Type `quit` or press Ctrl-D to
leave.

## How a turn works

The Responses API selects from eight allowlisted live functions and a project
knowledge search. Python validates the
arguments, calls the corresponding local function, and sends a compact structured
result back for explanation. Production models, the existing Kalshi scanner, and
SQLite supply the facts. For ranked results, Python prints the canonical numbered
list, side, projection, probability, ask, raw edge, flags, and scan timestamp.
The language model explains the evidence. Build the local project knowledge
index with `.venv/bin/python -m nba_platform.rag update`. For local MCP transport,
use `.venv-mcp/bin/python ask_trader.py --mcp`. See [RAG](RAG.md) and [MCP](MCP.md).

The scanner runs against a disposable SQLite backup taken through a read-only
connection. Its normal NBA context refreshes, prediction cache writes, and scan
audit writes go to that temporary copy. The scanner uses public Kalshi market-data
GETs and the existing production NBA data client. Each refresh removes the
temporary copy on completion. Model registry queries read the original database
through a read-only connection.

| Tool | Evidence supplied |
| --- | --- |
| `scan_today_markets` | Completion time, coverage, optional slate-filtered counts, candidates, passes and comparable price-gap counts |
| `get_top_opportunities` | Locally ranked contracts filtered by prop, side, date window, probability, edge and permitted pass statuses |
| `analyze_player_prop` | Up to four matching contracts by player, prop and optional integer threshold |
| `get_opportunity_details` | Contract facts, model evidence, quote freshness, risks and available context for one ticker |
| `get_player_context` | Verified player and game context available in the mapped scan |
| `get_model_status` | Active model registry, validation dates, supported props, source freshness and research status |
| `compare_props` | Side-by-side data for two to four specific tickers |
| `explain_risk_flag` | Deterministic meaning for supported scanner and model flags |
| `search_project_knowledge` | Cited excerpts from approved methodology and research for historical context |

## Asking questions

- “Give me the best 6 props today and explain why.”
- “What are the strongest NO-side opportunities?”
- “Only show assists with at least a 10 percentage-point raw edge.”
- “Show the biggest raw disagreements, including passes.”
- “Why did Harden assists get MODEL_PASS?”
- “Compare Harden assists and Stephon Castle PRA.”
- “What does teammate availability effect unvalidated mean?”
- “Does the model agree with the market on most currently comparable props?”
- “Why number 2?” followed by “What about just tonight’s games?”

The session keeps the last three question-and-answer pairs and the last displayed
ranking’s filters, tickers and sides in memory. A numerical follow-up can identify
the original ticker and fetch current details. If a ticker disappears from the
current scan, its current details are unavailable. Filter refinements use the last
ranking as context. `today` uses the configured project time zone. `tonight` means
verified tipoffs from 5 p.m. through the end of that day. The broad scan summary
covers open markets from the scanner’s NBA series discovery. Its counts can
include future slates.

## Ranking and evidence

Candidate ranking uses the scanner’s existing preliminary policy. Eligible
candidates are ordered by side-specific raw edge, then model probability and
ticker. A requested side must independently meet the scanner’s edge and
probability filters to qualify as a candidate. Ordinary rankings exclude passes.
When requested, the raw-disagreement ranking mixes eligible candidates and
selected pass types by descending probability-minus-ask gap. A minutes stability
ranking can use the recorded coefficient of variation where available. For
agreement summaries, a comparable contract counts as below the 10 pp cutoff
when all of its comparable sides are below that absolute gap.

Fewer candidates than requested produce a shorter list. Zero candidates stays
zero. A `MODEL_PASS` or `MARKET_PASS` can still be discussed by name or included
explicitly in a diagnostic ranking. A large raw gap can coexist with failed
model, context, or market checks. Probabilities are conditional on playing.
Raw edge is model probability minus displayed ask in percentage points. Fees,
slippage and nonparticipation settlement can affect any realized result.

A projection and probability are model facts. A timestamped quote is a market
fact. A numerical context adjustment requires explicit validated evidence.
`TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED` identifies teammate availability as
relevant context without an established numerical adjustment. For example,
an absence could shift touches or creation responsibilities. This is an
interpretation, and the size of that shift is unknown. The chat only names
affected teammates when current structured evidence contains their status.
If generated ranking prose uses recommendation wording alongside passes, the
terminal replaces it with an explanation drawn from the local ranking and flags.

## Freshness and failure handling

A complete scan can be reused for up to 180 seconds, shortened by the existing
scanner quote-age setting when it is stricter. The completion timestamp and
each modeled quote must meet that limit. Partial scans with fresh modeled
quotes can serve immediate follow-ups for up to 60 seconds with a coverage
warning. Within a turn, comparisons recheck quote age, market close, model
age, and tipoff using scanner policy. Stale quotes and their gaps are omitted.
Missing or stale modeled quotes mark coverage partial. A failed refresh does
not fall back to expired prices. Quote age is measured from local REST fetch
time, and exchange snapshots can lag.

Missing credentials, OpenAI failures, and tool failures produce safe messages.
The scanner and other existing NBA Trader entry points can still be run
independently. A live refresh can take time, especially with many series or
when the NBA context API needs to refresh.

## Cost, privacy and boundaries

The controller allows at most seven Responses API requests per turn, with
no SDK retries and up to 950 output tokens per request. Ranked tool payloads
contain at most 12 contracts, comparisons at most four, and history is bounded.
There is a request counter in local memory. No chat transcript is written to
disk. Requests ask OpenAI not to store Response objects using `store=False`.
The question, bounded recent history, and selected tool evidence, including
retrieved excerpts when requested, are sent to OpenAI to produce the reply.
Service-side handling is governed by the account’s
API data settings.

The API key is used as an authorization credential. The app suppresses raw SDK
and upstream diagnostics and exposes no credential, arbitrary query, shell, or
trade execution tool. It cannot submit, cancel, buy, or sell an order. The
existing Kalshi private key and `.env` remain ignored by Git.

The chat covers verified, supported pregame markets and the context returned by
the existing scanner. It cannot supply unavailable player roles, confirmed
primary defenders, minute-level game activity, or unvalidated causal effects.
The production database must exist and the system temporary directory needs
enough space for one full SQLite snapshot. Exploratory model artifacts stay
outside the chat’s production inference path.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests
```
