# Research archive

- `legacy/scripts/` preserves exploratory loaders, dataset builders, points
  and minutes training/comparisons, and older evaluation and ablation commands.
- `legacy/models/` preserves the old models. The V3 points benchmark and both
  registered prop suites stay under `models/`.
- `legacy/*.csv` contains aggregate historical comparison and ablation results.
- `outputs/history/` contains the earlier project audit, implementation report
  and Kalshi verification reports. Paths inside dated reports describe the tree
  at the time of those runs.
- `../docs/v1_1/` and `../models/research/v1_1_20261112/` contain the research
  writeups and retained artifacts. `backfill_v11.py`, `run_v11_research.py`,
  `summarize_v11.py`, and `evaluate_prospective.py` remain root commands.
  The V1.1 public registry report uses repository-relative paths for privacy.

Private archives retain the original training CSVs, row-level model predictions
and holdouts, and provider backfill data. These are unnecessary for the class
demo. To replay an old script, use a scratch working directory, copy the
appropriate archived input CSVs and private DB there, and set `PYTHONPATH` to the
repository root so scripts can import `database.py`. Scripts expect their
historical relative paths. In particular, a legacy V3 comparison can write a
model file under its working directory. Keep all outputs in the scratch copy.

To replay the V1.1 research, provision the private V3 training CSV, a private
production database copy, and an authorized backfill directory. The research
command accepts `--raw-directory` and `--output`. Report regeneration also
requires the run's held-out prediction rows. Historical metrics and
fingerprints are preserved for review.

The largest legacy regression artifact
(`legacy/models/points_regression_model.joblib`) also remains in the private
archive. The bundled artifacts cover the preserved active models and original
registered suites.
