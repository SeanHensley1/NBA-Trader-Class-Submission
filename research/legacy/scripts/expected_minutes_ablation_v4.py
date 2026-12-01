import os
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import (
    OneHotEncoder,
    StandardScaler
)
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)


# ============================================================
# SETTINGS
# ============================================================

DATA_FILE = "training_dataset_v4.csv"

OUTPUT_FILE = "expected_minutes_ablation_results_v4.csv"

TARGET = "target_points"

TEST_PERCENT = 0.20


# ============================================================
# CHECK FILE
# ============================================================

if not os.path.exists(DATA_FILE):

    raise FileNotFoundError(
        f"{DATA_FILE} was not found."
    )


# ============================================================
# LOAD DATA
# ============================================================

print()
print("V4 EXPECTED-MINUTES ABLATION TEST")
print("=" * 75)


data = pd.read_csv(
    DATA_FILE
)


data["game_date"] = pd.to_datetime(
    data["game_date"]
)


# Keep strict chronological order.
data = (
    data
    .sort_values(
        [
            "game_date",
            "player_id"
        ]
    )
    .reset_index(drop=True)
)


print(
    "Total rows:",
    len(data)
)

print(
    "Total columns:",
    len(data.columns)
)


# ============================================================
# SAFETY CHECK
# ============================================================

if "expected_minutes" not in data.columns:

    raise RuntimeError(
        "expected_minutes is missing from training_dataset_v4.csv"
    )


if "target_minutes" in data.columns:

    raise RuntimeError(
        "target_minutes is still present. "
        "That would create leakage."
    )


print(
    "expected_minutes present: ✅"
)

print(
    "target_minutes absent: ✅"
)


# ============================================================
# REMOVE SAME-GAME TARGETS
# ============================================================

target_columns = [

    "target_points",
    "target_rebounds",
    "target_assists",
    "target_threes",

    "target_20_plus",
    "target_25_plus",
    "target_30_plus"
]


drop_columns = (
    target_columns
    +
    ["game_date"]
)


all_feature_columns = [

    column

    for column in data.columns

    if column not in drop_columns
]


# ============================================================
# TWO FEATURE SETS
# ============================================================

# Model A:
# Everything except expected_minutes.
# This recreates a V3-style model on the EXACT SAME V4 rows.

without_expected_minutes = [

    column

    for column in all_feature_columns

    if column != "expected_minutes"
]


# Model B:
# Same exact features + expected_minutes.

with_expected_minutes = (
    all_feature_columns
)


print()
print("FEATURE SETS")
print("=" * 75)


print(
    "Without expected_minutes:",
    len(without_expected_minutes)
)


print(
    "With expected_minutes:",
    len(with_expected_minutes)
)


print(
    "Difference:",
    len(with_expected_minutes)
    -
    len(without_expected_minutes)
)


# ============================================================
# TARGET
# ============================================================

y = data[
    TARGET
].astype(float)


# ============================================================
# EXACT SAME CHRONOLOGICAL SPLIT
# ============================================================

split_index = int(
    len(data)
    *
    (1 - TEST_PERCENT)
)


y_train = y.iloc[
    :split_index
].copy()


y_test = y.iloc[
    split_index:
].copy()


print()
print("TIME-BASED SPLIT")
print("=" * 75)


print(
    "Training rows:",
    len(y_train)
)


print(
    "Testing rows:",
    len(y_test)
)


print(
    "Training ends:",
    data[
        "game_date"
    ].iloc[
        split_index - 1
    ].date()
)


print(
    "Testing begins:",
    data[
        "game_date"
    ].iloc[
        split_index
    ].date()
)


# ============================================================
# LAST-10 PPG BASELINE
# ============================================================

baseline_predictions = (

    data[
        "last10_ppg"
    ]
    .iloc[
        split_index:
    ]
    .astype(float)
)


baseline_mae = mean_absolute_error(
    y_test,
    baseline_predictions
)


print()
print("LAST-10 PPG BASELINE")
print("=" * 75)


print(
    "MAE:",
    round(
        baseline_mae,
        3
    ),
    "points"
)


# ============================================================
# MODEL FACTORY
# ============================================================

def create_model(feature_columns):

    categorical_candidates = [

        "player_id",
        "team_id",
        "opponent_team_id",
        "season"
    ]


    categorical_features = [

        column

        for column in categorical_candidates

        if column in feature_columns
    ]


    numeric_features = [

        column

        for column in feature_columns

        if column not in categorical_features
    ]


    numeric_pipeline = Pipeline(

        steps=[

            (
                "missing",
                SimpleImputer(
                    strategy="median"
                )
            ),

            (
                "scale",
                StandardScaler()
            )
        ]
    )


    categorical_pipeline = Pipeline(

        steps=[

            (
                "missing",
                SimpleImputer(
                    strategy="most_frequent"
                )
            ),

            (
                "one_hot",
                OneHotEncoder(
                    handle_unknown="ignore",
                    sparse_output=False
                )
            )
        ]
    )


    preprocessor = ColumnTransformer(

        transformers=[

            (
                "numeric",
                numeric_pipeline,
                numeric_features
            ),

            (
                "categorical",
                categorical_pipeline,
                categorical_features
            )
        ]
    )


    regressor = GradientBoostingRegressor(

        n_estimators=300,

        learning_rate=0.03,

        max_depth=2,

        loss="huber",

        random_state=42
    )


    model = Pipeline(

        steps=[

            (
                "preprocessor",
                preprocessor
            ),

            (
                "regressor",
                regressor
            )
        ]
    )


    return model


# ============================================================
# TEST ONE FEATURE SET
# ============================================================

def test_model(
    name,
    feature_columns
):

    print()
    print(
        "TRAINING:",
        name
    )

    print(
        "-" * 75
    )


    X = data[
        feature_columns
    ].copy()


    X_train = X.iloc[
        :split_index
    ].copy()


    X_test = X.iloc[
        split_index:
    ].copy()


    model = create_model(
        feature_columns
    )


    model.fit(
        X_train,
        y_train
    )


    predictions = model.predict(
        X_test
    )


    mae = mean_absolute_error(
        y_test,
        predictions
    )


    rmse = (
        mean_squared_error(
            y_test,
            predictions
        )
        ** 0.5
    )


    r2 = r2_score(
        y_test,
        predictions
    )


    print(
        "MAE:",
        round(
            mae,
            3
        ),
        "points"
    )


    print(
        "RMSE:",
        round(
            rmse,
            3
        )
    )


    print(
        "R²:",
        round(
            r2,
            4
        )
    )


    print(
        "Improvement vs last-10 PPG:",
        round(
            baseline_mae
            -
            mae,
            3
        ),
        "points"
    )


    return {

        "model":
            name,

        "feature_count":
            len(feature_columns),

        "mae":
            mae,

        "rmse":
            rmse,

        "r2":
            r2,

        "improvement_vs_last10":
            baseline_mae
            -
            mae
    }


# ============================================================
# MODEL A
# ============================================================

without_result = test_model(

    "V3 features WITHOUT expected_minutes",

    without_expected_minutes
)


# ============================================================
# MODEL B
# ============================================================

with_result = test_model(

    "V4 features WITH expected_minutes",

    with_expected_minutes
)


# ============================================================
# COMPARE
# ============================================================

results = pd.DataFrame(

    [
        without_result,
        with_result
    ]
)


results.to_csv(
    OUTPUT_FILE,
    index=False
)


without_mae = (
    without_result[
        "mae"
    ]
)


with_mae = (
    with_result[
        "mae"
    ]
)


improvement = (
    without_mae
    -
    with_mae
)


percent_improvement = (

    improvement
    /
    without_mae
    *
    100
)


print()
print()
print("EXPECTED-MINUTES ABLATION RESULTS")
print("=" * 75)


print()
print(
    "WITHOUT expected_minutes"
)

print(
    "MAE:",
    round(
        without_mae,
        3
    )
)


print()
print(
    "WITH expected_minutes"
)

print(
    "MAE:",
    round(
        with_mae,
        3
    )
)


print()
print(
    "EXPECTED-MINUTES EFFECT"
)

print(
    "-" * 75
)


print(
    "MAE improvement:",
    round(
        improvement,
        3
    ),
    "points"
)


print(
    "Percent improvement:",
    round(
        percent_improvement,
        2
    ),
    "%"
)


# ============================================================
# DECISION
# ============================================================

print()


if improvement >= 0.10:

    print(
        "EXPECTED MINUTES "
        "MEANINGFULLY IMPROVED "
        "POINT PREDICTIONS ✅"
    )


elif improvement > 0:

    print(
        "EXPECTED MINUTES HELPED, "
        "BUT THE GAIN IS SMALL ⚠️"
    )


elif improvement == 0:

    print(
        "EXPECTED MINUTES MADE "
        "NO DIFFERENCE ⚠️"
    )


else:

    print(
        "EXPECTED MINUTES MADE "
        "THE POINT MODEL WORSE ❌"
    )


print()
print(
    "Results saved as:",
    OUTPUT_FILE
)


print()
print(
    "V4 EXPECTED-MINUTES "
    "ABLATION COMPLETE ✅"
)