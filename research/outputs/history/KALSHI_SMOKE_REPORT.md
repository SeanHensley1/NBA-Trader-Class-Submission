# Kalshi continuation smoke report

Live scan timestamps are UTC; the run was on November 16, 2026 Pacific time.

## Live result

```json
{
  "scan_id": "f26e1df8-21e6-47d4-b598-d759be8c30a2",
  "started_at": "2026-11-17T02:56:29.868738+00:00",
  "completed_at": "2026-11-17T02:57:58.431190+00:00",
  "status": "COMPLETE",
  "errors": [],
  "series_examined": 4300,
  "nba_series": 209,
  "markets_examined": 13926,
  "nba_markets_detected": 13926,
  "player_props_detected": 5557,
  "parsed": 1154,
  "mapped": 0,
  "unmapped": 5557,
  "probabilities_attached": 0,
  "yes_edges": 0,
  "no_edges": 0,
  "by_prop": {
    "unsupported": 4403,
    "assists": 192,
    "points": 243,
    "pra": 177,
    "rebounds": 258,
    "threes": 284
  },
  "mapped_by_prop": {},
  "statuses": {
    "UNMAPPED": 5557
  },
  "settings": {
    "attempts": 3,
    "timeout_seconds": 20,
    "request_delay_seconds": 0.12,
    "max_pages": 200,
    "max_quote_age_seconds": 300,
    "minimum_raw_edge": 0.1,
    "policy_status": "PRELIMINARY_NOT_VALIDATED",
    "max_model_age_seconds": 900,
    "minimum_model_probability": null,
    "maximum_ece": null
  },
  "discovery_scope": "All open markets in metadata-identified NBA Sports series; not all exchange markets",
  "price_note": "REST snapshots may lag. Conditional probability minus displayed ask, not EV or a profitability claim.",
  "mapping_success_rate": 0.0
}
```

## Example scanner output

```text
Kalshi read-only scan: COMPLETE | 13926 NBA-scope markets examined
Player props: 5557 | Mapped: 0 | Probabilities: 0 | Unmapped: 5557
PLAYER                 PROP     EVENT   PROJ   YES%   ASK   RAW EDGE  NO%   ASK   RAW EDGE ECE    STATUS
Brandin Podziemski     threes   >=1     -      -      1.00   -      -      0.01   -      -     UNMAPPED
  KXNBA3PT-26NOV16GSWNOP-GSWBPODZIEMSKI2-1 | 2026-11-16 | MARKET_GAME_ALREADY_STARTED_OR_FINISHED
Brandin Podziemski     threes   >=2     -      -      1.00   -      -      0.01   -      -     UNMAPPED
  KXNBA3PT-26NOV16GSWNOP-GSWBPODZIEMSKI2-2 | 2026-11-16 | MARKET_GAME_ALREADY_STARTED_OR_FINISHED
Brandin Podziemski     threes   >=3     -      -      1.00   -      -      0.01   -      -     UNMAPPED
  KXNBA3PT-26NOV16GSWNOP-GSWBPODZIEMSKI2-3 | 2026-11-16 | MARKET_GAME_ALREADY_STARTED_OR_FINISHED
Brandin Podziemski     threes   >=4     -      -      0.40   -      -      0.91   -      -     UNMAPPED
  KXNBA3PT-26NOV16GSWNOP-GSWBPODZIEMSKI2-4 | 2026-11-16 | MARKET_GAME_ALREADY_STARTED_OR_FINISHED
Brandin Podziemski     threes   >=5     -      -      0.19   -      -      0.96   -      -     UNMAPPED
  KXNBA3PT-26NOV16GSWNOP-GSWBPODZIEMSKI2-5 | 2026-11-16 | MARKET_GAME_ALREADY_STARTED_OR_FINISHED
Draymond Green         threes   >=1     -      -      0.84   -      -      0.96   -      -     UNMAPPED
  KXNBA3PT-26NOV16GSWNOP-GSWDGREEN23-1 | 2026-11-16 | MARKET_GAME_ALREADY_STARTED_OR_FINISHED
Prices are dollars per $1 contract. RAW EDGES are probability-price differences, NOT EV.
Probabilities are conditional on playing. Fees, slippage and nonparticipation settlement are not modeled.
ACTIONABLE_CANDIDATE means a preliminary research filter passed; no execution exists.
Scan ID: f26e1df8-21e6-47d4-b598-d759be8c30a2
```

## Verification

Current live model attachment and raw-edge verification are BLOCKED by market availability: the supported contracts are for games already started. No future-game probabilities were attached to those contracts. Separately, all 447 saved genuine November 12 live probabilities matched the current active production method exactly; see kalshi_historical_verification.json for historical arithmetic examples, which are not current opportunities.

3 scan runs retained. The original November 12 scan remains intact. Each new snapshot/mapping/comparison table has 5557 rows for this scan.

57 tests passed, 0 failed, 0 skipped. No production models, datasets, research artifacts or model registries changed. The optional feature-provider argument is the only production-engine source change.

## Mapping reasons

```json
{
  "UNSUPPORTED_CONTRACT_VARIANT": 4141,
  "MARKET_GAME_ALREADY_STARTED_OR_FINISHED": 1154,
  "UNSUPPORTED_PROP": 171,
  "UNSUPPORTED_THRESHOLD_WORDING": 67,
  "UNRECOGNIZED_RESOLUTION_RULE": 24
}
```

## Model risks

```json
{}
```

## Model limitations observed

```json
{}
```

See [KALSHI_INTEGRATION.md](KALSHI_INTEGRATION.md) for semantics, policy, commands and limitations. ZERO trade execution capability was added.

## What was already present versus finished now

The public GET client, initial rule parser, production adapter, CLI and append-only tables were already implemented. The interrupted November 12 run had completed, with 480 mappings and 447 probability attachments, but end-of-scan quotes were stale.

This continuation added production-feature batching and parity tests, the roster lookup index/catalog reuse, corrected live threes/PRA wording and Los Angeles team aliases, post-inference quote refresh with rule-change guards, explicit started-game rejection before inference, preliminary policy configuration, all-candidate structured access/CLI, additional tests, documentation and preservation verification.

The last live scan finished in approximately 89 seconds. All 1,154 parsed contracts concerned games already started; none was incorrectly paired with a next-game prediction. A fresh positive pregame model/price smoke test remains pending eligible market listings. This is an external availability limitation, not a passing test of a currently mapped opportunity.

## Scope and files

- Existing production source modified: `nba_platform/engine.py` adds an optional feature provider; default query behavior remains unchanged.
- Scanner files created before or during this integration: `markets/__init__.py`, `markets/kalshi_client.py`, `markets/kalshi_parser.py`, `markets/market_mapper.py`, `markets/batch_features.py`, `markets/opportunity_scanner.py`, `markets/storage.py`, `scan_kalshi.py`, `kalshi_config.json`.
- Tests: `tests/test_kalshi.py`, `tests/fixtures/kalshi/points.json`. Existing test files preserved.
- Documentation/evidence: `docs/KALSHI_INTEGRATION.md`, this report, `docs/kalshi_verification.json`, `docs/kalshi_historical_verification.json`.
- Added SQLite tables: `kalshi_scan_runs`, `kalshi_market_snapshots`, `kalshi_market_mappings`, `kalshi_model_comparisons`; added roster lookup index `kalshi_roster_player_time`.
- Expected writes to existing database tables: API capabilities/freshness, schedule/roster/injury context and prediction audit records. Historical stat rows, original predictions, model registries and execution-related tables remain unchanged.
- `.env` and `kalshi_private_key.pem` ignore rules verified using an isolated temporary Git repository; the workspace itself has no Git repository. The private key was not read by this scanner. Auth verifier and dependency files were preserved.

All 5,557 retained player-related records contained the four bid/ask dollar fields and source update/close timestamps. Field presence does not mean a quote is executable; zero/one asks and known zero size are rejected for comparison.

The broad player-related count includes unsupported awards/variants; it is not 5,557 supported stat markets. The parsed stat breakdown is 243 points, 192 assists, 258 rebounds, 284 threes and 177 PRA. FGM, FGA, turnovers, PR, PA and RA are supported by the parser/model interface but were not recognized in this live catalog.

## Historical arithmetic example — not a current opportunity

The genuine November 12 scan saved Patrick Williams points >= 10 (equivalent to over 9.5) for his November 13 game, projection 8.47, using `props_v1_20261112`. At that original inference time the saved quote was 114 seconds old:

- YES: model 36.5633%, ask $0.49, raw difference −12.4367 percentage points.
- NO: model 63.4367%, ask $0.66, raw difference −2.5633 percentage points.

The record had lineup/teammate warnings and is not a candidate. These are reconstructed historical arithmetic checks; original end-of-scan stale edges were not overwritten. All 447 saved live probability attachments matched the unchanged production probability function exactly.
