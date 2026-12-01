# Multi-agent orchestration

NBA Trader supports an optional multi-agent explanation mode alongside the
existing single-assistant mode. It is an AI-assisted NBA market decision-support
system using multi-agent orchestration, MCP tools, RAG, predictive models, and
workflow automation. It is not a guaranteed betting system.

```mermaid
flowchart TD
  User[User] --> Orchestrator[Orchestrator Agent]
  Orchestrator --> Model[Model Analyst Agent]
  Orchestrator --> Market[Market Analyst Agent]
  Orchestrator --> Risk[Risk Analyst Agent]
  Orchestrator --> Research[Research Agent]
  MCP[Read-only MCP live tools] --> Model
  MCP --> Market
  MCP --> Risk
  RAG[Local RAG project knowledge] --> Research
  Model --> Orchestrator
  Market --> Orchestrator
  Risk --> Orchestrator
  Research --> Orchestrator
  Orchestrator --> Final[Final explanation]
```

In direct mode, the existing local tool adapter supplies the live evidence. In
`--mcp` mode the same eight read-only tools are supplied by the local MCP server.
The orchestrator requests only the evidence needed for a question and reuses a
fresh market scan; specialists do not independently rescan markets.

## Agent responsibilities

| Agent | Evidence boundary | Responsibility |
| --- | --- | --- |
| Model Analyst | Production projection, probabilities, model version, calibration and supported model warnings | Explain prediction direction, magnitude, and model-specific uncertainty. It does not interpret market prices. |
| Market Analyst | Kalshi quote, freshness, market status and explicitly supplied raw gap | Explain prices and raw comparison gaps, distinguish them from validated EV/profit, and flag unusable or stale quotes. |
| Risk Analyst | Existing NBA Trader status, risk flags and their deterministic reasons | Explain actionability while preserving the system's status. It cannot promote `MODEL_PASS` or `MARKET_PASS`. |
| Research Agent | Retrieved passages from the approved local RAG index | Explain historical findings and design rationale with source citations. It cannot supply current model, market, or player facts. |
| Orchestrator Agent | User intent, retrieved tool results, and scoped specialist interpretations | Select specialists, gather compact evidence, preserve disagreements and compose the final response. |

This is multi-agent orchestration rather than one assistant with multiple
tools: specialist agents have separate instructions and field-allowlisted
payloads, and only the orchestrator receives their interpretations for
synthesis. The model pipeline, market scanner, risk policy, RAG source content,
MCP tool definitions and MCP tool behavior remain unchanged.

## Routing and evidence

Routing is intent-based and avoids invoking every agent for every question:

- “What does the model say about the top points opportunity?” routes to Model
  Analyst.
- A current market-price question routes to Market Analyst.
- A status or risk-flag question routes to Risk Analyst.
- A project-history question routes to Research Agent.
- “Why don't we trust teammate availability?” routes to Risk Analyst and
  Research Agent.
- A strongest model-versus-market disagreement routes to Model, Market and
  Risk Analysts, and Research Agent when historical/status rationale is
  requested.

The orchestrator gathers live evidence through one relevant read-only tool call,
with at most one additional call for RAG or deterministic risk-flag meaning.
The shared tool adapter reuses a current scan across the turn. Model, market,
risk and research evidence are separately projected onto explicit field
allowlists before each specialist receives it. Missing fields are represented
as missing evidence, not inferred. Numeric claims absent from specialist
evidence are withheld; synthesis cannot override the risk engine's classification.

The predictive model remains the sole numerical authority for projections and
probabilities. The scanner remains authoritative for quote comparisons and
candidate/pass status. RAG provides historical project context only. The final
response distinguishes model facts, market facts, risk status, retrieved
research, and interpretation.

## Run modes and controls

```sh
python ask_trader.py
python ask_trader.py --agents
python ask_trader.py --mcp
python ask_trader.py --mcp --agents
```

`--agents` is opt-in; omitting it preserves the single-assistant experience,
including `python ask_trader.py --mcp`. `OPENAI_AGENT_MODEL` optionally selects
the model for orchestrator and specialists; it defaults to `OPENAI_MODEL`, then
the existing default. Per turn, orchestration is bounded to two evidence-tool
requests, four specialist responses, and one synthesis response. Prompts and
specialist payloads are compact, calls are sequential, and Responses API storage
is disabled. The terminal records the names of agents invoked for each answer.

## Limitations

Predictions and market prices remain uncertain. Probabilities are conditional
on participation. A large raw gap does not guarantee profit and omits fees,
slippage, fill quality, and settlement effects. Risk checks can block an
apparently strong discrepancy. No trade execution or order-placement tools are
included.
