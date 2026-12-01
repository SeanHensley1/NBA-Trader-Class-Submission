# NBA Trader architecture

NBA Trader is a probability-based decision-support system. It helps a user
understand where statistical estimates and displayed NBA prop prices disagree,
and why risk checks may make a large gap research-only.

```mermaid
flowchart TD
  NBA[BALLDONTLIE] --> Data[SQLite and pregame features]
  Data --> Model[Saved production NBA models]
  Kalshi[Public Kalshi quotes] --> Risk[Market mapping, comparison and risk checks]
  Model --> Risk
  Risk --> Tools[Shared read-only NBA Trader tools]
  Docs[Reviewed project documents] --> RAG[Local RAG vector search]
  Tools --> MCP[Local MCP server]
  MCP --> Orchestrator[Optional Orchestrator Agent]
  Tools --> Orchestrator
  RAG --> Research[Research Agent]
  Orchestrator --> ModelAgent[Model Analyst Agent]
  Orchestrator --> MarketAgent[Market Analyst Agent]
  Orchestrator --> RiskAgent[Risk Analyst Agent]
  Orchestrator --> Research
  ModelAgent --> Orchestrator
  MarketAgent --> Orchestrator
  RiskAgent --> Orchestrator
  Research --> Orchestrator
  Orchestrator --> MultiAnswer[Multi-agent explanation]
  Tools --> Single[Existing single-assistant controller]
  MCP --> Single
  Single --> SingleAnswer[Single-assistant explanation]
```

## Sources of evidence

The predictive models estimate player statistics and conditional prop
probabilities from prepared NBA features. The scanner maps a verified pregame
contract to a model result and compares each usable ask with its own side's
probability. The risk policy determines the comparison status. The probability
minus ask gap excludes execution costs and settlement effects.

MCP makes those existing read-only functions callable through a standard local
protocol. The same functions support terminal chat directly and in MCP mode.
The scanner isolates its audit and refresh writes in a disposable SQLite copy.

RAG searches reviewed methodology, research and risk documentation. Its passages
are historical project knowledge. The current scanner and model registry govern
today's odds, status, probabilities and model versions. Historical research
cannot supply a missing current quote or player status.

OpenAI coordinates tool requests and explains the returned evidence. Live facts,
retrieved research and plausible interpretations have different evidentiary
weight. The default remains single-assistant tool orchestration. The optional
multi-agent mode adds a routing orchestrator with separate model, market, risk,
and research evidence boundaries; each specialist receives only a compact,
role-specific allowlist, and the orchestrator combines their interpretations.
MCP continues to expose the same eight read-only tools, and local RAG supplies
historical context only to the research role. See [multi-agent orchestration](MULTI_AGENT.md).
The daily update and scan commands remain independently callable and can be
scheduled separately.

## Why retain the direct V3 points model?

V3 is an independent direct points benchmark alongside the production prop
suite. Keeping the benchmark preserves comparison and continuity across
experiments. V1.1 challenger comparisons used common evaluation rows, and neither
research fold met the promotion sample requirements. See the V1.1 research report
for fold-specific results and the modeling guide for historical validation gates.

## Why wait to automate trading?

The preliminary risk policy can flag model-versus-market gaps for review. The
project has yet to validate a prospective execution and profitability policy
covering fees, fill prices, participation and settlement. Keeping trading
manual and outside NBA Trader lets the team measure decision quality while
preserving a read-only class demonstration.

## Where to find the implementation

`nba_platform/` owns the production models' feature and inference pipeline,
local database schemas, and registry lookup. `markets/` implements Kalshi
discovery and model-to-quote comparisons. The root chat controller and shared
tool contracts expose the same read-only functions directly or through the
root MCP stdio commands. `nba_platform/rag/` holds local retrieval, and
`research/` holds historical workflows and output summaries.

The submission bootstraps either a fictional demo or an empty local live
database. The portable registry resolves the original model artifacts and
verifies their hashes. Production data stays private. See [local state and model
paths](PORTABILITY.md).
