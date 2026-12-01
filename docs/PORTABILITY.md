# Portable local state

The submission history contains source, reviewed reports, synthetic fixtures,
and saved model artifacts. The historical production database, dataset inputs,
raw research backfills and row-level research exports stay private.

`python -m nba_platform.bootstrap --demo` initializes a new local database from
the code schemas and fixture generator. Use the same command without `--demo`
for an empty live database. The bootstrap writes the selected configuration's
DB path by default and accepts `--database PATH`. For normal commands, point
`NBA_CONFIG` to a config that uses that same database. Filenames in a custom
config resolve relative to that config. See the [live workflow](../README.md#live-data-and-daily-automation).

The bootstrap verifies the artifact hashes against `models/registry.json`
before creating the destination. It seeds both original prop versions and the
V3 benchmark, with the same active flags and evidence. The repository-relative
artifact references are resolved from the repository root. New registry rows
for bundled artifacts use the same convention. External paths remain available
for local configurations. On a private copy with an old absolute prop path,
the loader tries the original file first and, if it is missing, uses the
configured prop directory and the exact registered version and filename. The
existing SHA-256 check still applies. No automatic activation, model retraining,
or DB rewrite is part of this process.

The legacy V3 training CSV remains a private input for retraining and
historical research. Place an authorized copy at `training_dataset_v3.csv`
or `research/legacy/training_dataset_v3.csv` to reproduce that work. It is not
required for saved-model inference or tests. See [research archive](../research/README.md)
for the other historical inputs and outputs.
