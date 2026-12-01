"""Render immutable research metrics into a review report. Never promotes models."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd


def summarize(directory, output):
    directory=Path(directory);results=json.loads((directory/'results.json').read_text())
    games=json.loads((directory/'game_results.json').read_text());selection=json.loads((directory/'selection.json').read_text())
    manifest=json.loads((directory/'manifest.json').read_text());pred=pd.read_csv(directory/'holdout_predictions.csv')
    lines=['# NBA Trader V1.1 research report','',
      'No active model was replaced. These are retrospective EXPERIMENTAL challengers, not production-ready promotions.',
      'The existing CLI continues using V1 and the separate V3 benchmark. Research artifacts use a separate format and cannot be activated with the production registry command.',
      '', '## Evaluation', '',
      'Whole game dates separate fit, selection, residual estimation, calibration and testing. Target-specific challengers are chosen by selection MAE, never test MAE. Training inputs from learned upstream components are out-of-time predictions. Exact per-stage boundaries are in `chronology.json`.',
      'The two refit origins are retrospective, not a prospective walk-forward deployment. The historical block is playoff-heavy; the current block is only three dates. Neither is enough to establish stable superiority.',
      'Both folds fail the existing minimum 500 test-row and 500 calibration-row requirements: historical 369/270; current 483/450. Prop-specific MAE/Brier/ECE gate outcomes are in `promotion_review.json`. No model is promoted.',
      'New regressors use 60 boosting iterations and 15 leaves. Paired feature/weight experiments use identical settings and rows. Frozen V1 uses its original settings; differences against V1 cannot be attributed solely to refitting.', '']
    for name,info in manifest.items():
        lines+=['### '+name,'','| Block | Start | End | Player appearances |','|---|---|---|---:|']
        for block,b in info['blocks'].items():lines.append(f"| {block} | {b['start']} | {b['end']} | {b['rows']} |")
    lines+=['','## Prop and component comparisons','','Lower MAE, Brier and ECE are better. Brier/ECE use the incumbent’s fixed half-point grid on identical rows. Challenger calibration uses only its calibration block; incumbent calibration remains frozen. Current-season high lines outside the grid have not been validated.','']
    rng=np.random.default_rng(42);intervals=[]
    for fold in manifest:
        lines+=['### '+fold,'','| Target | Selection winner | V1 MAE | Challenger MAE | Δ MAE | V1 Brier | Challenger Brier | V1 ECE | Challenger ECE | Promote? |',
                '|---|---|---:|---:|---:|---:|---:|---:|---:|---|']
        for r in [x for x in results if x['fold']==fold]:
            lines.append(f"| {r['target']} | {r['challenger']} | {r['incumbent']['mae']:.3f} | {r['challenger_metrics']['mae']:.3f} | {r['mae_delta']:+.3f} | {r['incumbent_probability']['brier']:.4f} | {r['challenger_probability']['brier']:.4f} | {r['incumbent_probability']['ece']:.4f} | {r['challenger_probability']['ece']:.4f} | No |")
            p=pred[(pred.fold==fold)&(pred.target==r['target'])].copy()
            p['delta']=abs(p.actual-p.challenger)-abs(p.actual-p.incumbent)
            groups=p.groupby('game_date').delta.agg(['sum','count']).to_numpy()
            samples=rng.integers(len(groups),size=(2000,len(groups)))
            d=groups[samples,0].sum(axis=1)/groups[samples,1].sum(axis=1)
            intervals.append(dict(fold=fold,target=r['target'],dates=len(groups),mae_delta=r['mae_delta'],
                                  lower=float(np.quantile(d,.025)),upper=float(np.quantile(d,.975)),
                                  note='Date-cluster bootstrap, conditional on selected model; three-date intervals are unstable'))
        lines+=['','| Target | V1 RMSE | Challenger RMSE | V1 log loss | Challenger log loss | Challenger empirical 80% interval coverage |',
                '|---|---:|---:|---:|---:|---:|']
        for r in [x for x in results if x['fold']==fold]:
            lines.append(f"| {r['target']} | {r['incumbent']['rmse']:.3f} | {r['challenger_metrics']['rmse']:.3f} | {r['incumbent_probability']['log_loss']:.4f} | {r['challenger_probability']['log_loss']:.4f} | {r['challenger_probability']['interval_80_coverage']:.1%} |")
        g=games[fold];v=g['v3_common_points']
        lines+=['',f"V3 common-row points comparison ({v['rows']} rows): V3 MAE **{v['v3']['mae']:.3f}**, V1 prop MAE **{v['incumbent_prop']['mae']:.3f}**, challenger MAE **{v['challenger']['mae']:.3f}**.",
                f"V3/challenger disagreement versus challenger absolute-error correlation: {v['disagreement_error_correlation']:.3f}. No penalty is applied.", '']
    lines+=['## Separate ablations','','All available candidate selection and test errors are saved in `selection.json`. Unavailable fitting evidence is marked NOT_READY rather than filled with zero.','',
            '| Fold | Target | Candidate | Δ selection MAE vs expanding basic | Δ test MAE vs expanding basic |','|---|---|---|---:|---:|']
    for fold in manifest:
        for target in ['fga','assists','turnovers','points','rebounds','threes','minutes']:
            choices=[r for r in selection if r['fold']==fold and r['target']==target and 'mae' in r]
            base=next(r for r in choices if r['candidate']=='expanding')
            for r in choices:
                if r['candidate']=='expanding':continue
                lines.append(f"| {fold} | {target} | {r['candidate']} | {r['mae']-base['mae']:+.4f} | {r['test_mae']-base['test_mae']:+.4f} |")
    lines+=['','## Game competitiveness','','The blowout cutoff is the 75th percentile of absolute fitting margins; it is re-estimated only from each earlier fitting prefix for cross-fitted features. Final calibrated game probabilities are reporting outputs; downstream feature ablations use the raw chronological probability.', '',
            '| Fold | Test games | Blowout cutoff | Margin MAE | Margin baseline MAE | Blowout Brier | Prior Brier | Win Brier |',
            '|---|---:|---:|---:|---:|---:|---:|---:|']
    for name,g in games.items():lines.append(f"| {name} | {g['test_games']} | {g['threshold']:.1f} | {g['margin']['mae']:.3f} | {g['margin_baseline_mae']:.3f} | {g['blowout']['brier']:.4f} | {g['blowout_prior_brier']:.4f} | {g['win']['brier']:.4f} |")
    lines+=['','Role/usage associations and actual minutes changes in large-margin games are in `role_minutes.csv`. Those are descriptive, not causal effects. Actual historical starter status is not available for the whole fitting period. The `blowout` and `minutes` ablations test learned numerical connections; no arbitrary minutes deduction is used.',
            '', '## Feature families and interpretation', '',
            '- `expanding`, `rolling`, `decay_90`, `decay_365`, `season_2`, `season_4`: the same basic player history/rest/home features, with different training windows/weights. Multipliers and half-lives are experimental grid values, not production rules.',
            '- `pace`: prior team/opponent pace and their combined estimate.',
            '- `defense`: points allowed plus observed opponents’ FGA, 3PA, assists, turnovers and rebounds. Incomplete team totals remain missing.',
            '- `role_usage`: historical usage, touches, passes and possessions.',
            '- `tracking`: lagged potential assists, passes, drives, drive FGA, touches and possession time.',
            '- `matchup`: the offensive player’s prior matchup-stat rates aggregated across historical defenders. This is NOT a predicted upcoming defender.',
            '- `lineup`: lagged five-player-combination on/off net-rating differences and on-court exposure. This is an observed association, not a causal effect or a verified future lineup.',
            '- `minutes`: out-of-time predicted minutes. `blowout`: out-of-time expected margin and large-margin probability.',
            '- `structural_chain`: predicted minutes/usage/possessions feed FGA; predicted FGA feeds 3PA and FTA; learned shooting rates produce FGM, 3PM, FTM and points. Predictions obey attempts/makes constraints.',
            '- `full`: combined families. Exact input columns and component winners per target are in `results.json`; actual selected tree-split columns are in `selected_feature_usage.json`.',
            '', '## Coverage and unavailable context', '',
            'See `feature_coverage.csv` for every feature’s overall/current-season covered percentage, missingness and date range. Raw source coverage and access evidence are in `docs/v1_1/DATA_ACCESS.json`.',
            'Bounded tracking/matchup/lineup backfill covers October 20–November 11, 2026 only. It improves current-season coverage but provides very few nonmissing fitting examples before October 26. Missing history remains NaN. Retrospective data availability is assumed after the prior game date; exact historical publication times and subsequent corrections are not reconstructed.',
            'Teammate co-participation associations use scored-complete games and observed same-team intervals, minimum 10 observations in each group and shrinkage toward zero. `teammate_associations.csv` labels missing participation UNKNOWN, never injury. Without a historical pregame availability archive these are NOT eligible prediction features.',
            'The internal defender scenario function labels USER_ASSUMED, reports sample size and shrunk evidence, and falls back from player/defender to similar-role defender to team to player baseline. It deliberately does not adjust a full-game projection or invent probabilities: no validated matchup-exposure model exists. This limitation is explicit even when partial-exposure history is substantial.',
            'Five-player lineup statistics and a single play-by-play/starting-lineup probe are available. Historical full-game combination aggregates were backfilled and evaluated; a complete possession-by-possession stint reconstruction and timestamped future-lineup archive were not built. This is not an API-unavailable claim.',
            '', '## Upgrade disposition', '',
            '| Upgrade | Disposition |', '|---|---|',
            '| Current-season refits and weighting | IMPLEMENTED and evaluated; EXPERIMENTAL; no promotion |',
            '| Separate FGA/assists/turnovers pace and defense | IMPLEMENTED and evaluated; target-specific mixed results |',
            '| Opportunity/efficiency chain | IMPLEMENTED and evaluated; EXPERIMENTAL |',
            '| Game competitiveness / minutes connection | IMPLEMENTED; calibrated blowout probability TESTED BUT REJECTED for production (worse than prior Brier in both folds); artifacts remain EXPERIMENTAL |',
            '| Teammate effects as pregame inputs | NOT POSSIBLE WITH CURRENT DATA evidence quality; descriptive shrinkage study implemented |',
            '| Lineup effects | EXPERIMENTAL lagged combination-stat features; true reconstructed stint model not implemented |',
            '| Defender adjustment | EXPERIMENTAL historical features/scenario evidence; verified assignment and calibrated numerical scenario adjustment unavailable |',
            '| Probability calibration | IMPLEMENTED; bank/calibration/test separation; several challengers worse than incumbent |',
            '| Prospective settlement and monitoring | IMPLEMENTED; no eligible completed real forecasts yet |',
            '', '## Production, storage and commands', '',
            'No production database migrations, active-registry changes, original model writes or query-interface changes. Only a separate `data/research/prospective.sqlite` settlement table is created. It appends revised outcome observations and never edits old prediction records. Existing query logging supplies timestamped feature/context snapshots. Context not modeled by the incumbent remains Unknown/None.',
            'Artifacts are research-format models, not drop-in PropSuite replacements. Do not activate them using `nba_platform.registry`. A reviewed deployment adapter and further prospective validation would be a separate step.',
            '```bash', '.venv/bin/python run_daily.py', '.venv/bin/python -m nba_platform.research.status', '.venv/bin/python nba_trader.py', '.venv/bin/python evaluate_prospective.py', '.venv/bin/python -m unittest discover -s tests -v', '```',
            'To reproduce in a NEW immutable directory:', '```bash', '.venv/bin/python run_v11_research.py', '```',
            'Do not rerun a completed research output directory. Daily ingestion remains the existing `run_daily.py`; it does not retrain or promote challengers.',
            '', '## Files and verification', '',
            'Added: `backfill_v11.py`, `run_v11_research.py`, `summarize_v11.py`, `evaluate_prospective.py`; `nba_platform/research/{__init__,features,models,contexts,monitoring,status}.py`; `tests/test_v11.py`; `docs/v1_1/` reports; bounded raw JSON under `data/research/v1_1_backfill/`; immutable experimental artifacts/reports under this research version. Pre-change snapshot/fingerprints are under `backups/v1_1_20261112T194816Z/`.',
            'Existing production source files were not modified. See `docs/v1_1/VERIFICATION.json` for tests, CLI smoke checks and preservation results.']
    Path(output).write_text('\n'.join(lines)+'\n')
    (directory/'mae_uncertainty.json').write_text(json.dumps(intervals,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory');p.add_argument('--output',default='docs/v1_1/REPORT.md')
    a=p.parse_args();summarize(a.directory,a.output)
