# NBA Trader project audit

## Starting state and preservation

Audit date: 2026-11-12. This directory is not a Git repository. A full source/model/CSV archive and SQLite backup were created in `backups/20261112T080057Z/` before edits. `.env` was excluded and never printed. `inventory.json`, `schema.json`, and `manifest.json` in that directory list every original file, CSV header/count, model schema, and file fingerprint.

SQLite passed `PRAGMA quick_check`. Original tables: players (613), player_game_stats (70,360), player_load_status (613), player_advanced_stats (81,782), advanced_load_status (613), injury_snapshots (69). Player-game and advanced tables have composite primary keys. History covers 2023–2025 NBA seasons, through 2026-06-13. Historical coverage is a selected player population, not a guaranteed complete NBA roster archive.

## Existing code

- `database.py`, `bulk_load.py`, `load_advanced_stats.py`, `load_injury_snapshots.py`, `main.py`: original ingestion/storage and interactive lookup. Many loaders execute on import; production services avoid importing those scripts.
- `build_dataset.py`, `build_dataset_v2.py`, `build_dataset_v3.py`: historical datasets. V3 has 60,862 rows, 127 columns, including 18 added minutes/team/opponent features.
- `compare_points_models*.py`, `train_points_model.py`, `train_model.py`, `evaluate_model.py`, `ablation_test.py`, `audit_advanced_stats.py`: preserved research/evaluation scripts. Original chronological splits generally use row positions and can divide a calendar date.
- `build_minutes_dataset_v4.py`, `train_minutes_model_v4.py`, `generate_expected_minutes_v4.py`, `expected_minutes_ablation_v4.py`: preserved experimental minutes work.
- `predict_pregame.py`: historical model smoke test, not upcoming-game prediction.
- `build_pregame_features.py`: reusable V3 formulas with strictly earlier dates; current signature lacks the keyword options expected by the newer service. This is a necessary compatibility repair.
- `nba_platform/`, `run_daily.py`, `update_nba_data.py`, `upcoming_games.py`, `predict_upcoming_games.py`, `data_quality_report.py`, `dashboard.py`, `tests/test_platform.py`: unfinished prior production work. No production tables had been initialized in the original database. Existing dashboard/trading scaffolding is retained but this phase adds no dashboard, market, or execution integration.

## Incumbent and experiments

`models/best_points_model_v3.joblib` is the incumbent: sklearn GradientBoostingRegressor pipeline, 119 inputs, reported historical MAE 4.65566. Its exact feature schema is in the backup inventory. All 66 advanced rolling inputs remain required by this artifact. No expected-minutes input is required. Existing saved model weights will not be overwritten or auto-promoted.

Other saved points classifiers/regressors and `best_minutes_model_v4.joblib` remain research artifacts. Existing MAEs are not evidence of calibrated prop probabilities. New models require separate target-specific reports and explicit status. New probability results are conditional on appearing in a game, because the historical dataset does not reliably identify DNP/inactive participation.

## Findings / assumptions

- Initial regression suite: 3 failures and 2 errors caused by the pregame signature mismatch. A previous updater test also depended on UTC vs local calendar date; tests must use an explicit shared clock.
- Calendar-date validation replaces row splits in new work only. No current injury snapshot will be used as historical training evidence.
- Current active rosters take precedence over historical team IDs. Unknown availability, lineups, defender assignments, or missing tracking stay unknown.
- Existing team box-score sums may omit players; opponent volume features require observed scoring to reconcile with official team scores.
- API documentation checked at https://nba.balldontlie.io/ and https://www.balldontlie.io/openapi/nba.yml . Actual account access is tested separately and recorded in `api_capabilities`; documentation alone does not establish subscription access.

Implementation manifest and final test/model results will be appended after verification.

## Completed changes and verification

The active generalized prop version is `props_v1_20261112`. Incumbent `pregame_v3` remains unchanged. All seven core props, four combos, and supporting minutes/3PA/FTA/FTM passed prototype historical gates. Individual unselected candidates remain experimental; game and halftime models are NOT_READY. Detailed validation and coverage live in `docs/IMPLEMENTATION_REPORT.json` and the immutable model version directory.

### Files added

- `PROJECT_AUDIT.md`
- `README.md`
- `collect_live_snapshots.py`
- `docs/MODELING.md`
- `models/props/props_20261112T080623/ablation.csv`
- `models/props/props_20261112T080623/holdout_predictions.csv`
- `models/props/props_20261112T080623/suite.joblib`
- `models/props/props_20261112T080623/validation.json`
- `models/props/props_v1_20261112/ablation.csv`
- `models/props/props_v1_20261112/holdout_predictions.csv`
- `models/props/props_v1_20261112/suite.joblib`
- `models/props/props_v1_20261112/validation.json`
- `nba_platform/collection.py`
- `nba_platform/engine.py`
- `nba_platform/engine_schema.sql`
- `nba_platform/game_model.py`
- `nba_platform/prop_features.py`
- `nba_platform/prop_models.py`
- `nba_platform/quality.py`
- `nba_platform/query.py`
- `nba_platform/registry.py`
- `nba_trader.py`
- `pregame_predictions.csv`
- `tests/test_engine.py`
- `train_prop_models.py`
- `verify_nba_api.py`
- `docs/IMPLEMENTATION_REPORT.json`

### Existing files modified

- `.gitignore`
- `build_pregame_features.py`
- `config.json`
- `data_quality_report.py`
- `nba_platform/api.py`
- `nba_platform/config.py`
- `nba_platform/data.py`
- `nba_platform/pipeline.py`
- `nba_platform/storage.py`
- `requirements.txt`
- `tests/test_platform.py`
- `nba_trader.db`: additive tables and current data only; no original historical records changed.

### New database tables

`data_freshness`, `pipeline_runs`, `events`, `schedule_games`, `game_sync`, `roster_snapshots`, `injury_batches`, `model_registry`, `predictions`, `market_snapshots`, `opportunities`, `decisions`, `trades`, `api_capabilities`, `raw_stat_records`, `supplemental_sync`, `lineup_snapshots`, `prop_model_registry`, `prop_predictions`, `live_snapshots`.

### Operational verification

- Real daily update: 176 games checked, 170 newly represented games, 4,577 basic rows and 4,936 advanced rows inserted. No prior basic rows updated. Injuries refreshed (106 entries). History current through 2026-11-11.
- Today’s four matchups: 98 successful incumbent projections, 41 logged skips, zero prediction errors.
- Repeated real update: zero new/updated basic rows, zero advanced inserts, 630 unchanged player rows skipped, zero duplicate prediction records.
- Live CLI conversation resolved Stephen Curry’s next game on 2026-11-13, returned points and threes probabilities, maintained follow-up context, and returned PASS for actual uncertainty/policy reasons. No fake response was substituted.
- All original rows in players, player_game_stats, player_advanced_stats, player_load_status, advanced_load_status and injury_snapshots compare equal to the backup. All original saved-model and research-CSV fingerprints match. SQLite quick_check = ok.
- The initial sandbox-only daily run failed on network access and is retained in the event log. Approved network runs subsequently succeeded. This is an environment restriction, not unavailable subscription access.

### Final model results

Fit: 2023-12-02–2025-04-20. Selection: 2025-04-21–2025-12-08. Residual bank: 2025-12-09–2026-01-24. Distribution selection/calibration: 2026-01-25–2026-03-18. Final test: 2026-03-19–2026-11-11 (8,949 appearances).

| Target | MAE | Brier | ECE | Status |
|---|---:|---:|---:|---|
| minutes | 5.077 | 0.1055 | 0.0120 | VALIDATED |
| points | 4.695 | 0.1231 | 0.0096 | VALIDATED |
| rebounds | 1.920 | 0.1351 | 0.0092 | VALIDATED |
| assists | 1.372 | 0.1213 | 0.0071 | VALIDATED |
| threes | 0.908 | 0.1244 | 0.0115 | VALIDATED |
| turnovers | 0.914 | 0.1377 | 0.0101 | VALIDATED |
| fgm | 1.798 | 0.1274 | 0.0148 | VALIDATED |
| fga | 2.852 | 0.1060 | 0.0088 | VALIDATED |
| fg3a | 1.545 | 0.1139 | 0.0049 | VALIDATED |
| fta | 1.692 | 0.1436 | 0.0118 | VALIDATED |
| ftm | 1.391 | 0.1417 | 0.0114 | VALIDATED |
| pra | 6.159 | 0.1144 | 0.0097 | VALIDATED |
| pr | 5.660 | 0.1192 | 0.0093 | VALIDATED |
| pa | 5.171 | 0.1162 | 0.0101 | VALIDATED |
| ra | 2.656 | 0.1283 | 0.0079 | VALIDATED |

V3 and the challenger share 5,546 historical test rows after V3’s training cutoff. V3 MAE = 4.6443; challenger MAE = 4.6845 on those same rows. V3 is not replaced. The challenger’s 4.6945 overall points MAE includes additional current-season rows and must not be compared directly against the smaller V3 subset.

### API/data limitations and next work

Verified account access: games, active players, injuries, basic stats, advanced v2, passing, drives, possessions, rebounding, catch-and-shoot, pull-up shooting, paint touches, post touches, shot defense, historical matchups and projected lineups. Recent supplemental collection retained 2,917 matchup records and 280–326 records per tracking family. Projected lineups returned zero rows for the requested upcoming games; their status stays unknown.

The live snapshot collector is implemented but live-game capture has not been verified against an in-progress game. Historical matchup data is not a verified current defender assignment. Tracking is collected broadly, but remains outside the trained prop suite until enough historical coverage supports fair ablation. Numerical teammate injury/lineup effects, learned possession/usage/potential-assist/rebound-opportunity models, game strength probability and blowout adjustments are not yet validated. These remain explicitly unavailable instead of inferred from fabricated context.

Recommended next work: accumulate timestamped lineup/injury/live context; add controlled historical tracking backfills; validate rolling/current-season calibration and high-line subgroups; model teammate and game-competitiveness effects only with reliable historical evidence. Market, OpenAI, social-feed, MCP and execution integrations were not added. Existing earlier dashboard/trading scaffolding was preserved.

### Final automated test run

`python -m unittest discover -s tests -v`: **21 passed, 0 failed**. Coverage includes V3 load/schema/training parity; old and new historical replay; date splits; actual/database preservation; updater idempotence; player/stat parsing and follow-up context; injury/experimental/stale guards; probability bounds, monotonicity and push normalization; combo consistency; persistence/invalidation; secret-safe API failures; invalid box-score transaction rollback; existing dashboard compatibility. A previously fetched real API box score was revalidated in a rollback-only transaction: 24 unchanged rows, zero inserts/updates.

Fresh model reports remain immutable. `docs/IMPLEMENTATION_REPORT.json` contains the complete file/table inventory, access-check results, validation reports, operational counts and test summary.
