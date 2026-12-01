# Kalshi NBA scanner

This layer reads public Kalshi markets, maps explicit full-game player-stat events to the existing production NBA Trader query engine, and stores comparisons. It contains no order submission, cancellation, trading, sizing, OpenAI, Polymarket or dashboard integration.

## Commands

From a clean checkout, initialize the configured live database once (without
`--demo`). The scanner opens an existing database; it does not create one.
Bootstrap with the same `NBA_CONFIG` value, if set, that the scanner will use.

```bash
.venv-mcp/bin/python -m nba_platform.bootstrap
```

Then, from the project directory and with the project environment active:

```bash
python scan_kalshi.py
python scan_kalshi.py --top 6 --include-passes
python scan_kalshi.py --prop assists --min-edge 0.05 --include-passes
python scan_kalshi.py --candidates-only --json
python scan_kalshi.py --all --json
python -m unittest discover -s tests -v
```

Every command scans live data and appends a new scan. `--all` displays all discovered player records, including UNMAPPED, and overrides `--top`. `--candidates-only` returns all preliminary candidates without diagnostic fallback. It cannot be combined with `--all` or `--include-passes`. A result with no candidates is valid. Default terminal output shows diagnostic passes if there are no candidates; JSON does not silently change its filter.

If every contract is unmapped, default terminal output shows the reasons, prioritizing recognized prop types. Kalshi can retain open markets after tipoff; a known started/finished contract is rejected before inference. The engine must not attach its prediction for a different, later game.

Other implemented filters: `--player`, `--team`, `--game` (NBA game ID, Kalshi event ticker or date), `--min-probability`, `--max-ece`. ECE is measured holdout calibration error; no synthetic confidence score is used. `--config` chooses the NBA configuration; `--scanner-config` chooses a scanner policy file. Relative NBA paths follow the existing config loader.

## Architecture and API

- `markets/kalshi_client.py`: allowlisted public GET routes, timeouts, bounded retries/backoff, deduplication, cursor-loop detection, redirect rejection, sanitized failures. No key is loaded for market discovery.
- `markets/kalshi_parser.py`: explicit settlement clauses, supported stat aliases, integer-event mapping, dollar/cents price parsing and freshness.
- `markets/market_mapper.py`: exact normalized player identity through the existing resolver, both game teams and date, pregame checks, active production registry, `QueryEngine.ask`, and the active suite's probability method for alternate thresholds.
- `markets/batch_features.py`: calls the unchanged production feature builder with multiple players on the same date. All outcomes are missing and the original strictly-prior-date cutoff is preserved. An optional `feature_provider` argument is the only production-engine change; the default remains the original single-query function.
- `markets/opportunity_scanner.py`: discovery, model comparison, quote refresh after inference, policy and structured ranking.
- `markets/storage.py`: four new tables and atomic immutable scan bundles.

Production base: `https://external-api.kalshi.com/trade-api/v2`.

Live discovery uses `GET /series?category=Sports`, `GET /markets?series_ticker=...&status=open`, and `GET /events?series_ticker=...&status=open`. The client also supports read-only market detail and orderbook GETs; the scanner currently uses listing quotes, not orderbook depth. Official references: [series](https://docs.kalshi.com/api-reference/market/get-series-list), [markets](https://docs.kalshi.com/api-reference/market/get-markets), [events](https://docs.kalshi.com/api-reference/events/get-events).

NBA series are discovered from title/tags, excluding WNBA/NCAA, rather than a hardcoded ticker prefix. Counts are scoped to markets in NBA-tagged Sports series, **not every market on the exchange**. Player-related metadata includes unsupported player variants and awards; these are reported conservatively as unmapped rather than interpreted as ordinary props. Failed series retrieval produces PARTIAL and CLI exit 2. Successful completion is exit 0; top-level failure is exit 1.

## Mapping and settlement

Supported stat names are points, rebounds, assists, threes, turnovers, fgm, fga, pra, pr, pa and ra. Availability depends on the live catalog. Threes recognizes “made three-pointers”; combos recognize “combined points, rebounds, and assists”.

Rules must identify the player, statistic, condition, both game teams and original scheduled date. The parser retains both rule paragraphs and the original title, checks explicit strikes against rule semantics, and rejects conflicting titles. Player matching must be exact after normalization: fuzzy interactive name matching is insufficient. Los Angeles C/L are explicit aliases for Clippers/Lakers; ambiguous city-only matchups are rejected. Unknown names, unsupported wording and non-next-game markets remain UNMAPPED.

For integer-valued statistics:

| YES event | Existing probability interface |
|---|---|
| X >= n | Over n − 0.5 |
| X > n | Over n + 0.5 |
| X <= n | Under n + 0.5 |
| X < n | Under n − 0.5 |
| X == n | Push at integer n |

The event adapter is reusable, but live normalization requires recognized wording and matching metadata. Binary NO is the complement of YES; an integer exact-value event is not a sportsbook push. Rules using ranges, quarters/halves, averages, season totals, ladders, protected settlements, multi-leg or ambiguous outcomes are unsupported. Boundary lines outside the existing query interface are rejected.

Probabilities are **conditional on entering the game**. Standard observed Kalshi rules settle nonparticipants and certain cancellations to a fair price. That settlement value and participation probability are not modeled. Protected contracts have additional participation conditions and are excluded. Original rule text always travels with the comparison.

## Production predictions and explanations

Only active fingerprint-verified production suites are loaded. V1.1 research artifacts are never selected. Points retain the normal separate V3 benchmark. Shared inference inputs and projections may be reused within a scan for alternate lines; the active suite computes their probabilities and validation-range flags are recalculated. A cached result never overrides game identity.

Each attached result includes projection, YES/NO probabilities, model version/status, confidence metrics, source prediction ID/time, expected minutes, NBA freshness, availability and risk flags. Prepared features are explicitly labeled as such; they are not per-feature numerical contributions. Displayed injury, lineup, defender and pace context does not establish that the selected estimator used it. No causal explanation is invented.

## Quotes, raw edges and policy

Prices are dollars per $1 contract. Explicit `_dollars` fields take precedence; legacy integer-cent fields are divided by 100. Missing/malformed/nonfinite quotes remain missing. Zero/one asks, crossed side quotes and known zero ask size are conservatively unusable. NO ask size can be checked against the YES bid size. Depth, fills and slippage are not estimated; unknown size is disclosed in the normalized record.

`raw_yes_edge = model_yes_probability - yes_ask`, with the same formula for NO. These are probability-price differences, **not expected value or evidence of profitability**. REST data may lag. Quotes are fetched again after model inference, and freshness/open status is rechecked. Missing or changed contracts cannot reuse old prices/probabilities. Original discovery and refreshed quote payloads are retained.

`kalshi_config.json` holds the preliminary policy:

- Minimum raw edge defaults to **0.10** (10 percentage points). This is a conservative screening choice with **no demonstrated optimality or trading validation**. Setting it to null disables candidates.
- Model probability and maximum ECE filters default to null; explicit CLI values override them for that scan only.
- Quote maximum age is 300 seconds; model snapshot maximum age is 900 seconds. Started games cannot become candidates.
- `MODEL_PASS`: invalid/unavailable/unvalidated model, stale NBA data, OUT or uncertain player, missing lineup, unresolved teammate effects, insufficient history, out-of-validation-range line or other production risk. Insufficient history is reported as `INSUFFICIENT_HISTORICAL_DATA`; other inference failures remain `MODEL_OR_FEATURE_ERROR`. Kalshi discovery/API failures are separately recorded in the scan report and can make its status `PARTIAL`. The unset normal-query recommendation threshold is excluded because this scanner has a separate policy.
- `MARKET_PASS`: usable model but missing/stale/closed quotes, unset threshold, or preliminary discrepancy/confidence filter not met.
- `ACTIONABLE_CANDIDATE`: at least one usable side clears all preliminary filters. This means **research candidate only**. It does not authorize or execute a trade.
- `UNMAPPED`: contract or player/game identity cannot be confidently linked.

Ranking prioritizes candidates, then market passes, model passes and unmapped records; within each group, descending best usable side edge. Output keeps both side prices and both raw edges. `--min-edge` also filters displayed rows; a model pass remains a model pass regardless of edge.

## Structured access

```python
from markets.opportunity_scanner import get_top_opportunities, get_actionable_opportunities

rows = get_top_opportunities(limit=6, prop='assists')
all_candidates = get_actionable_opportunities()
```

Both perform a fresh scan by default. Supply `records=` from an existing `scan()` to select from that recorded snapshot without another network request; historical selection does not certify current freshness. Optional filters: `minimum_raw_edge`, `minimum_model_probability`, `maximum_ece`, `game`, `team`, `player`, `prop`; top-N also accepts `include_passes` and `include_unmapped`. Returned objects are dictionaries, not terminal text, and require no OpenAI.

## Database and preservation

New tables in the existing SQLite database:

- `kalshi_scan_runs`: unique scan ID, timestamps, counts, policy, errors and bundle fingerprint.
- `kalshi_market_snapshots`: original API market/event/series and any refreshed quote payload.
- `kalshi_market_mappings`: normalized rule, threshold, identity, quotes and freshness.
- `kalshi_model_comparisons`: model probability/version, confidence, risks, raw edges and status.

Writes are atomic inserts. Replaying an identical scan ID is idempotent; changing data under the same ID raises instead of overwriting. Separate scans append separate snapshots. Prices and model outputs can support later movement/CLV studies, but automatic closing-price capture and settlement evaluation are not implemented.

The scanner also adds `kalshi_roster_player_time` on existing roster snapshots `(player_id, captured_at)` to accelerate the normal latest-roster lookup. This changes an index only, not any row. The measured lookup fell from 0.331 seconds to 0.009 seconds. Player names are resolved from one catalog per scan; the normal engine still verifies each player's current team.

The normal NBA query engine may refresh schedule, roster, lineup, injury and freshness caches and append/invalidate prediction audit entries. No historical box-score, training dataset, model artifact or registry write is introduced. The pre-integration snapshot and fingerprints remain in `backups/kalshi_20261113T060132Z/`.

## Security and remaining work

Public market scanning never loads the PEM or Kalshi key ID. The standalone `verify_kalshi_auth.py` launcher is separate. `.env` and `kalshi_private_key.pem` remain covered by `.gitignore`. The NBA query engine still uses the existing BALLDONTLIE environment credentials for its normal read-only refresh calls. No credential values, signatures or authentication headers belong in outputs.

Before OpenAI integration: establish stable prospective monitoring, decide treatment of nonparticipation and unsupported rule variants, and define a read-only tool schema wrapping these structured results. Any future assistant must preserve probabilities, original rules, model risks and preliminary labels without inventing adjustments. Do not add OpenAI in this phase.

The November 16 evening live check successfully read and stored the catalog, but all supported contracts were already in play or finished. Current live probability attachment and edge checks therefore remain blocked until eligible pregame markets are listed. The 447 genuine probability attachments from the earlier November 12 live scan were independently verified against the unchanged active suite. Historical edge arithmetic is labeled historical and is not published as a current opportunity. See [the smoke report](../research/outputs/history/KALSHI_SMOKE_REPORT.md) and [historical verification](../research/outputs/history/kalshi_historical_verification.json).

Before a dashboard: define snapshot age indicators, pass/unmapped presentation and refresh controls. Before considering trading: validate calibration and thresholds prospectively, fees/payout/participation semantics, depth/slippage and operational controls. None of those execution capabilities exists in this scanner.
