# Local NBA Trader MCP server

The official Python MCP SDK exposes the shared NBA Trader read-only tools using
stdio. The client starts the server as a subprocess. No listening port,
public URL or tunnel is needed. OpenAI continues to use Responses API function
calling. In MCP mode the local terminal client forwards live function calls to
the local server and sends the structured result back for explanation.

## Setup

Use a Python interpreter that satisfies the MCP requirement, such as Python
3.11, and run these commands from the project root.

```sh
python3.11 -m venv .venv-mcp
.venv-mcp/bin/python -m pip install --only-binary=:all: -r requirements-mcp.txt
```

Keep the existing Python 3.9 `.venv` for the original workflows. The MCP
environment is separate and ignored by Git.

## Start, discover, call and stop

To launch the stdio server directly, configure the MCP client to execute:

```sh
.venv-mcp/bin/python trader_mcp.py
```

For an external desktop client, use the absolute paths to both the interpreter
and script. A direct launch waits for MCP messages on stdin. Ctrl-C or closed
stdin stops the server. The bundled demo client starts and stops it automatically.

```sh
.venv-mcp/bin/python trader_mcp_client.py list
.venv-mcp/bin/python trader_mcp_client.py call get_model_status
.venv-mcp/bin/python trader_mcp_client.py call explain_risk_flag '{"risk_flag":"TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED"}'
.venv-mcp/bin/python trader_mcp_client.py call get_top_opportunities '{"limit":3,"prop_type":"assists","side":"NO"}'
.venv-mcp/bin/python ask_trader.py --mcp
```

The original `.venv/bin/python ask_trader.py` still calls the same local
functions directly. In either chat mode, type `quit` or close stdin to exit.

| Tool | Main arguments |
| --- | --- |
| `scan_today_markets` | Optional game window |
| `get_top_opportunities` | Optional limit, prop, side, edge, probability, pass flags, ranking and game window |
| `analyze_player_prop` | Player, prop, optional threshold |
| `get_player_context` | Player |
| `get_model_status` | None |
| `compare_props` | Two to four tickers |
| `get_opportunity_details` | Exact Kalshi ticker |
| `explain_risk_flag` | Risk flag |

Requests validate against the same input rules as normal chat. Results are
structured JSON. The server opens the configured production database read-only
for status. Market refreshes reuse the existing scanner and its disposable
database copy. The upstream NBA data client uses its configured credential for
authorized requests. Credentials, shell execution, filesystem queries, order
placement, cancellations and money movement are absent from the MCP interface.
Stdio and model-only tools require no public service. Kalshi and NBA refreshes
require their usual connectivity and can take several minutes.

Chat tool arguments use the advertised defaults when optional fields are
omitted. Side and ranking enums are case-insensitive; blank optional filters
are treated as unset. Edge and probability filters accept fractions (`0.10`),
percentage numbers (`10`), or percent strings (`"10%"`). Invalid chat
arguments return the expected schema to the model for one correction attempt;
invalid direct MCP calls return a field-specific validation error.

## Test

```sh
.venv-mcp/bin/python -m unittest discover -s tests
```
