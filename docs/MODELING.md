# Validation and confidence methodology

## Scope and data

The incumbent V3 point estimator is retained byte-for-byte. The new prop suite is a challenger with its own registry and status per target. `VALIDATED` means it passed the documented historical gates below; it does not mean guaranteed accuracy, validated profitability, or that it beat V3. User recommendations can still be PASS.

Training uses player appearances with positive minutes. These are **conditional-on-playing distributions**. The existing data cannot establish a reliable probability of DNP/inactive status. No current injury snapshots, current lineups, current rosters, or full-game stats enter historical pregame features. Every transform uses earlier calendar dates. All rows on a date stay together.

Observed team scores supply scoring/margin context. Aggregated opponent box-score volumes are used only when observed player scoring reconciles to the official team score. Otherwise those volumes stay missing. Team strength and pace are pregame features, not a validated win or blowout probability.

## Model selection and experiments

Dates are divided into consecutive blocks: 55% fitting, 15% model selection, 7.5% residual bank, 7.5% distribution selection/calibration, 15% final test. The fourth block is itself split by date: early dates select distribution type; later dates fit isotonic calibration. Final-test outcomes do not select hyperparameters, features, distributions, or fit calibration.

For each core and supporting target, compare last-5, last-10, last-20 and season averages, histogram gradient boosting with basic features, recency weighting (365-day half-life), added advanced inputs, and removed team context. All candidates for a target use identical rows/dates. Minutes are modeled first. A structural candidate learns target-per-minute rates, weighted by observed training minutes, then multiplies by **predicted** minutes at selection/calibration/test/inference. Actual target-game minutes never enter features. Rate predictions are not labeled improved unless the same-row selection metrics support it.

Outcomes: points, rebounds, assists, threes, turnovers, FGM, FGA, plus supporting minutes, 3PA, FTA, FTM. Supporting shot-efficiency ratios can be formed from projected makes/attempts. Learned expected usage, rebound chances and potential assists are not available yet; rolling historical usage and raw tracking storage are not substitutes for those models.

No new artifact replaces an existing version. Training creates a timestamped directory. The first prop artifact is registered for query use; subsequent training does not automatically activate it. V3 remains active in its separate incumbent registry.

## Probability methods

Compare global empirical residuals, residuals stratified by predicted minutes (30+ vs below 30, minimum 200 examples), and Poisson count CDFs for individual core stats. Distribution choice uses earlier calibration dates. Isotonic regression maps predicted CDF to observed threshold outcomes on later calibration dates. It is monotone, retaining a valid count CDF. Evaluation uses a fixed grid of half-point lines derived exclusively from fitting data. Brier, log loss, threshold accuracy, expected calibration error and ten reliability buckets are saved.

Integer lines include a push: P(over) + P(under) + P(push) = 1. Half-point lines have no push. A query outside the tested line range receives PASS. Probabilities at untested lines interpolate the calibrated CDF; they have not individually passed line-specific validation.

PRA/P+R/P+A/R+A projections equal the sum of component projections. Their residual samples use aligned vectors from the same player-game observations, preserving dependence between points, rebounds and assists. No independent-components probability calculation is used. Combo CDFs receive their own calibration and metrics.

## Historical validation gates

Configurable, recorded gates for each target:

- At least 500 final-test rows and 500 rows in the isotonic fitting block.
- MAE no worse than 1.02 times the best simple baseline on identical final-test rows.
- Brier score better than the earlier calibration block's marginal-prior baseline.
- Expected calibration error at most 0.05.

Failure labels the target EXPERIMENTAL. These are prototype historical quality gates, not statistical proof of superiority. Selection among many candidates can overfit a selection block. One final chronological holdout is implemented; repeated walk-forward and a truly prospective current-season evaluation are next steps. Rows and lines are correlated; there is no claim of independent sample size equal to all threshold observations.

For V3 comparisons, use only common test rows after its original row-split training cutoff. Report both MAEs, not the unrelated MAEs from earlier experiments. Model disagreement/error correlation is measured, but no arbitrary confidence bonus/penalty is applied.

## Confidence and PASS

There is no invented confidence percentage or HIGH/MEDIUM grade. Responses expose held-out MAE, Brier, calibration error, sample count, an empirical 80% residual interval, and recent minutes coefficient of variation. The residual interval is descriptive, not a conformal coverage guarantee. Role groups are named by prior minutes, not assumed star/starter labels. Reports stratify by role, minutes stability, home/away, season, pace, rest, and opponent historical margin.

Recommendations default to PASS because `minimum_probability` is unset. A user-selected threshold is a probability preference, not market edge or expected profit. OUT gives INVALID. Experimental status, stale data/model validation, unknown roster, unknown/stale lineup, injury uncertainty, teammate availability changes without validated adjustments, and out-of-range lines force PASS. Offline mode always forces PASS. Configurable volatility/disagreement cutoffs are explicit policies; none are enabled by default.

Teammate injury and lineup changes are stored as evidence and invalidate earlier decisions. Relevant features are rebuilt on each query. Numerical injury, lineup, matchup and blowout adjustments are intentionally absent until historically validated. Current defender assignments remain unknown. No model is trained to infer live assignments from historical matchups.

## Separate game model and future halftime work

`nba_platform/game_model.py` defines a separate game output contract with NOT_READY status. Training should use strictly prior team offense/defense, pace, rest, home court and timestamped availability. Evaluate margin MAE, total MAE, win Brier and calibration before passing competitiveness estimates into player-minutes models. There is currently no validated blowout probability or arbitrary minutes deduction.

`collect_live_snapshots.py` stores real provider payloads with collection timestamps and game state. It does not run pregame models on live games. A future halftime model must join genuinely captured halftime states to second-half outcomes, with date-separated fitting/calibration/testing. Choose an explicit target: second-half-only output or final-game output conditioned on halftime. Use first-half minutes/attempts/fouls, pace, score differential and availability changes. Do not manufacture snapshots from final box scores.
