# V1.1 pre-change audit

2026-11-12. Production snapshot and model/CSV fingerprints:
`backups/v1_1_20261112T194816Z/`. No active registry changes are authorized.

All 15 prop/support targets use `props_v1_20261112`, status VALIDATED.
V3 remains the separate `pregame_v3` benchmark. Selected methods:
points/rebounds/threes/FGM/3PA = structural rate × minutes;
assists/turnovers/FGA/minutes = no_context; FTA = direct; FTM = last20;
PRA/PR/PA/RA = sums of selected components.

Original fit: 2023-12-02–2025-04-20; selection: 2025-04-21–2025-12-08;
residual bank: 2025-12-09–2026-01-24; calibration: 2026-01-25–2026-03-18;
test: 2026-03-19–2026-11-11. Historical metrics do not establish current-season reliability.

Inputs include prior-date rolling/season means, variability, rest, home/away,
and selected team context. Raw tracking/matchup tables are not model inputs.
No numerical injury/lineup adjustment, primary-defender assignment, or blowout
model exists. No selected candidate uses exponential recency weights.

Basic history: 74,937 player rows; 2026 season: 4,559 rows, 170 games,
2026-10-20–2026-11-11. Original selected-player history is not a full roster archive.
Raw supplemental history: 24 games; 4,905 matchup rows, 528 defense rows,
549 passing and drives rows. Potential assists exists as `stats.potential_ast`.
Injury snapshots start 2026-09-28; roster snapshots start 2026-11-12.
Only eight lineup snapshots; no live snapshots or substitution/stint tables.
Historical pregame teammate availability cannot be inferred from missing box scores.

## Locked evaluation design

Two chronological refit origins; identical eligible rows for every candidate in a fold.
Historical fold: fit through 2026-04-15, selection 04-16–04-30,
residual bank 05-01–05-07, calibration 05-08–05-15, test 05-16–06-13.
Current fold: fit through 2026-10-26, selection 10-27–11-02,
residual bank 11-03–11-05, calibration 11-06–11-08, test 11-09–11-11.
All dates are whole game dates. Current fit includes early 2026–27 appearances.
The incumbent was already fixed before this task; these are retrospective comparisons,
not newly collected prospective evidence. Short current-season blocks require EXPERIMENTAL status.

Compare frozen incumbent, expanding refit, rolling 730-day refit, decay half-lives
90/365 days and current-season multipliers 2/4. Values are a preregistered experimental
grid, not production adjustments. Choose on selection MAE only; use later residual
and calibration blocks; never select using test results.

Separate pace, defense, historical usage/tracking, matchup-history and predicted-game
context ablations. Training-row upstream predictions must be generated from earlier
date blocks; no in-sample learned minutes/game/opportunity predictions as features.
Defender assignment remains unknown: aggregated historical matchup profiles do not
assert an upcoming primary defender. Any scenario is explicitly USER_ASSUMED.

New artifacts and reports go under a unique `models/research/` version. Production
registry and incumbent files stay untouched. No automatic promotion, even for an improvement.
