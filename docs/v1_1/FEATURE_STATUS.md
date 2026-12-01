# Production versus V1.1 research features

No challenger is active. USED below means numerical use in the incumbent projection
unless otherwise noted. Available context shown in a response is not evidence of a
numerical adjustment. Exact schemas/tree splits: ACTIVE_MODEL_AUDIT.json and research
selected_feature_usage.json. All models still use strictly earlier game dates.

| Production target | Method | Opponent defense / pace | Expected minutes | Role / rest / home | Historical FGA/3PA/FTA |
|---|---|---|---|---|---|
| Points | Structural | USED, team-level proxies | USED | USED | USED |
| Rebounds | Structural | USED, team-level proxies | USED | USED | USED |
| Assists | No context | AVAILABLE but not used | Interval/display only | USED | USED |
| Turnovers | No context | AVAILABLE but not used | Interval/display only | USED | USED |
| FGA | No context | AVAILABLE but not used | USED for conditional probabilities, not mean | USED | USED |
| FGM | Structural, capped by FGA | USED | USED | USED | USED |
| Threes | Structural, capped by FGM/3PA | USED | USED | USED | USED |
| PRA / PR / PA / RA | Component sum | USED through contextual components | USED through structural components | USED | USED |
| Supporting minutes | No context | AVAILABLE but not used | Output | USED | USED |
| Supporting 3PA | Structural | USED | USED | USED; home indirectly through minutes | USED |
| Supporting FTA | Direct context | USED | USED for probabilities, not mean | USED | USED |
| Supporting FTM | Last20, capped by FTA | USED indirectly through FTA cap | USED for probabilities, not mean | USED indirectly through cap | USED indirectly through cap |
| V3 points benchmark | Direct | USED | AVAILABLE but not used; historical minutes used | Historical role/rest USED; home column unused by fitted trees | FGA and shot-share features USED; not predicted attempts |

| Requested context | Production | Research result |
|---|---|---|
| Explicit current-season weighting | AVAILABLE but not used; season averages are used | EXPERIMENTAL 2×/4× and 90/365-day decay, with separate selection/test results |
| Teammate injuries | AVAILABLE for risk flags/invalidation; no numerical effects | Insufficient historical pregame availability. Shrunk co-participation study is descriptive, not an injury model |
| Upcoming lineup changes | AVAILABLE for guards; no numerical effects | Lagged historical five-player combination statistics EXPERIMENTAL; no future lineup assignment |
| True possession-level stint reconstruction | NOT IMPLEMENTED | A single play-by-play/starting-lineup probe confirms access; complete reconstruction is not implemented |
| Historical defender matchup records | AVAILABLE but not used | EXPERIMENTAL lagged offensive matchup profiles, tested separately |
| Verified upcoming primary defender | DATA UNAVAILABLE in stored pregame evidence | NOT IMPLEMENTED assignment model; USER_ASSUMED scenario evidence with fallback/shrinkage; no calibrated full-game adjustment |
| Blowout probability / minutes deduction | NOT IMPLEMENTED | EXPERIMENTAL game and minutes ablations; calibrated blowout model worse than prior Brier in both test folds, rejected for production |
| Predicted opportunity chain | Individual outputs available; only makes/attempt caps connect them | EXPERIMENTAL learned minutes/usage/possessions → attempts → efficiencies → scoring |

Current-season eligible-feature coverage ranges (all current-season rows, not just test):

| Family | Per-feature coverage |
|---|---:|
| Pace | 100% |
| Opponent defense / shot-volume | 99.71–100% |
| Role / usage | 88.54–100% |
| Backfilled tracking | 66.50% |
| Backfilled matchup-history rates | 49.19% |
| Backfilled lineup history | 66.38–66.50% |

The backfilled raw data cover 168 matchup games, 169 tracking games and 170 lineup-stat
games, October 20–November 11. Feature coverage is lower because strictly prior history
and minimum observations are required. This does not establish broad historical fitting
coverage: most new raw families are absent before this season. No missing values become zeros.

No current raw-data access failure was established. Historical pregame availability
and verified defender assignments are evidence gaps, not a claim that all provider
injury/lineup/matchup data are unavailable. Endpoint descriptions were checked against
https://www.balldontlie.io/openapi/nba.yml; actual payload counts are in DATA_ACCESS.json.
