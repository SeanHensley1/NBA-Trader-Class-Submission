# NBA Trader

NBA Trader is **AI-assisted, probability-based decision support** for NBA player
props. It helps an analyst answer a practical question: when a model and a
market disagree, what explains the gap, and what risk would make the result
research-only?

The project brings data, estimates, market quotes and research into one
conversation. You can inspect a discrepancy and its evidence before deciding
whether it deserves further study. The application has no order placement or
live trade execution.

## How it works

```mermaid
flowchart LR
    B[BALLDONTLIE] --> D[Local NBA data and features]
    D --> P[Saved prediction models]
    P --> E[Opportunity and risk engine]
    K[Public Kalshi quotes] --> E
    E --> M[Read-only local tools and MCP]
    R[Approved research and methodology] --> G[Local RAG retrieval]
    M --> O[Optional orchestrator]
    G --> RA[Research Agent]
    O --> MA[Model Analyst]
    O --> KA[Market Analyst]
    O --> RKA[Risk Analyst]
    O --> RA
    MA --> O
    KA --> O
    RKA --> O
    RA --> O
    O --> U[Final evidence-grounded explanation]
    M --> S[Existing single assistant]
    S --> U
```

| Part | Responsibility |
| --- | --- |
| BALLDONTLIE and SQLite | Collect and store NBA history, schedule, and availability for the live workflow. |
| Saved models | Estimate player statistics and conditional prop probabilities. The active prop suite is `props_v1_20261112`. The separate direct points benchmark is `pregame_v3`. |
| Kalshi and the risk engine | Read public quotes, verify that a contract matches a pregame player and statistic, then compare model probability with the corresponding ask and apply risk checks. |
| MCP | Expose the same eight read-only functions to local clients using stdio. |
| RAG | Retrieve short passages from reviewed project documentation, with file and line citations. |
| OpenAI | In the default mode, the assistant selects tools and explains evidence. Optional agent mode routes to specialists with separate evidence scopes before synthesis. |

A large raw discrepancy can still be `MODEL_PASS` when the supporting data is
stale or a relevant teammate effect has no validated adjustment. An analyst can
ask “Why did that market pass?” and then “What did the V1.1 research find about
teammate availability?” The assistant can use a current tool result and cite
the historical reasoning in the same response.

## Demo from a fresh checkout

Use Python 3.11 or newer and run these commands from the repository root.

```sh
python3.11 -m venv .venv-mcp
source .venv-mcp/bin/activate
python -m pip install --only-binary=:all: -r requirements-mcp.txt

python -m nba_platform.bootstrap --demo
python nba_trader.py --offline --query "Demo Guard points 20.5"
```

The bootstrap verifies the model hashes and creates a small local
`nba_trader.db`, using fictional box scores and a scheduled fictional game. It
refuses to overwrite an existing database. The demo requires no credentials.
The offline query runs the saved models while retaining an offline risk flag.
The numerical result illustrates the interface using synthetic inputs.

### RAG and MCP

```sh
python -m nba_platform.rag update
python -m nba_platform.rag search "unvalidated teammate availability historical pregame evidence"
python trader_mcp_client.py list
python trader_mcp_client.py call get_model_status
python trader_mcp_client.py call explain_risk_flag '{"risk_flag":"TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED"}'
```

The demo client launches the server and stops it automatically. For a third-party
local MCP client, configure `python trader_mcp.py` with absolute paths to the
interpreter and script. See [MCP setup](docs/MCP.md) and [RAG setup](docs/RAG.md).

### OpenAI terminal

Copy `.env.example` to the ignored `.env` and fill in your own `OPENAI_API_KEY`.
Use `OPENAI_MODEL` only to override the default. Then run either command:

```sh
python ask_trader.py
python ask_trader.py --mcp
```

Ask “Why is teammate availability effect unvalidated? Cite the V1.1 research.”
This works with the demo database. Use a real local NBA database for questions
such as “What are the strongest current model-versus-market discrepancies?”
or “Why was number two a MODEL_PASS?” Type `quit` to exit.

To demonstrate multi-agent orchestration while keeping the original mode
available, add `--agents`:

```sh
python ask_trader.py --agents
python ask_trader.py --mcp --agents
```

The orchestrator routes model questions to the Model Analyst, quote questions to
the Market Analyst, status questions to the Risk Analyst, and methodology or
historical questions to the Research Agent. A combined disagreement question
can invoke all four. `OPENAI_AGENT_MODEL` optionally overrides the model used
for orchestrator and specialist responses; otherwise it follows `OPENAI_MODEL`.
Each response reports which agents were invoked. Details and field-level
evidence boundaries are in [multi-agent orchestration](docs/MULTI_AGENT.md).

### Live data and daily automation

The full production database is private. To start a fresh live database, keep
the demo separate and create an ignored local configuration:

```sh
python -c 'import json; from pathlib import Path; c=json.loads(Path("config.json").read_text()); c["database"]="data/local/live.sqlite"; Path("config.local.json").write_text(json.dumps(c, indent=2)+"\n")'
export NBA_CONFIG="$PWD/config.local.json"
python -m nba_platform.bootstrap
python run_daily.py
python scan_kalshi.py --top 3
```

Set `BALLDONTLIE_API_KEY` in `.env` before the daily run. The daily command
fetches and checkpoints NBA data, verifies upcoming rosters and lineups, and
stores projections when adequate history exists. Run it periodically to build
history and refresh upcoming games. A newly initialized live DB may need more
historical coverage for player forecasts. If you already have a provider-
authorized historical database, use a private copy and point `NBA_CONFIG` at
it. See [Portability](docs/PORTABILITY.md) for registry and replay details.

Public Kalshi scanning uses public reads and needs no Kalshi signing key.
A separate optional auth check uses the Kalshi-specific requirements file.
Live discovery, mapping and probabilities depend on schedule, account access,
and data freshness. Unset `NBA_CONFIG` to return to the demo database.

### Optional Live Demo Using a Private Historical Database

GitHub/demo mode works without a private database and continues to use the
configured local bootstrap/demo database. For an optional live demonstration,
put a local-only `NBA_TRADER_DB_PATH=/path/to/private/nba_trader.db` line in
the ignored `.env`. The scanner and MCP chat read historical player games from
that database in read-only mode; current context, predictions, and standalone
scan snapshots remain in the class repository's local database (or the chat's
temporary database copy). The private database is never copied into this repo,
and its absolute path is not part of the tracked configuration.

To disable live-history mode, remove or comment out the line in `.env` and
unset `NBA_TRADER_DB_PATH` from the shell if it was exported. The local
bootstrap/demo workflow and tests then use only the class repository database.

## Tests and repository map

```sh
python -m unittest discover -s tests
```

Tests build small temporary databases from synthetic fixtures, verify the
published model artifacts, and use mocked provider responses for offline
coverage. The V3 feature-parity test checks all 119 columns against a frozen
row from the unchanged original builder. The suite includes RAG, MCP stdio,
chat orchestration, and disabled-execution checks.

- `nba_platform/` holds the production pipeline, feature builder adapters,
  prediction logic, schemas and registry. `nba_platform/rag/` handles retrieval.
- `markets/` contains Kalshi access, parsing, mapping, comparison, and scanning.
- Root `ask_trader.py`, `trader_chat_tools.py`, and `trader_tool_contracts.py`
  contain the chat controller and shared tools. Root `trader_mcp*.py` provides MCP.
- `models/` retains original artifact bytes and a portable registry manifest.
- `research/` and `docs/v1_1/` contain archived workflows and research evidence.
  [Research archive map](research/README.md)

See the [architecture guide](docs/ARCHITECTURE.md) and
[validation methodology](docs/MODELING.md) for context.

## Limitations and safety

Probabilities are conditional on the player participating. Raw edge is the
model probability minus the displayed ask. Fees, fill quality, settlement
effects, and future performance are outside that figure. Historical validation
does not establish profitable trading. Teammate availability can trigger a
risk flag, and an unvalidated effect receives no numerical adjustment.

MCP and chat expose read-only tools. They isolate market scan writes in a
disposable database copy. Standalone scanning persists audit snapshots to the
configured local database. The daily workflow deliberately updates local data.
OpenAI receives the question and selected tool evidence, including retrieved
passages when used. Keep credentials and private databases out of submissions.

Future work includes prospective calibration monitoring, better timestamped
availability history, and a smaller synthetic replay suite for more market
contract variants.
