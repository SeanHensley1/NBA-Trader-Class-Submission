import gc
import os

import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import (
    OneHotEncoder,
    StandardScaler
)
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)


# ============================================================
# SETTINGS
# ============================================================

INPUT_FILE = "training_minutes_v4.csv"

OUTPUT_FILE = "training_dataset_v4.csv"

PREDICTIONS_FILE = (
    "expected_minutes_walkforward_v4.csv"
)

TARGET = "target_minutes"

# First 20% of calendar dates are used only
# as the initial training history.
INITIAL_TRAIN_FRACTION = 0.20

# Then predict approximately 10% of dates
# at a time and expand the training window.
PREDICTION_BLOCK_FRACTION = 0.10


# ============================================================
# CHECK FILE
# ============================================================

if not os.path.exists(INPUT_FILE):

    raise FileNotFoundError(
        f"{INPUT_FILE} was not found."
    )


# ============================================================
# LOAD DATA
# ============================================================

print()
print("GENERATING WALK-FORWARD EXPECTED MINUTES")
print("=" * 75)


data = pd.read_csv(
    INPUT_FILE
)


data["game_date"] = pd.to_datetime(
    data["game_date"]
)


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
# REMOVE SAME-GAME OUTCOMES FROM MINUTES MODEL
# ============================================================

same_game_targets = [

    "target_minutes",

    "target_points",
    "target_rebounds",
    "target_assists",
    "target_threes",

    "target_20_plus",
    "target_25_plus",
    "target_30_plus"
]


drop_columns = (
    same_game_targets
    +
    ["game_date"]
)


feature_columns = [

    column

    for column in data.columns

    if column not in drop_columns
]


print(
    "Pregame minutes features:",
    len(feature_columns)
)


# ============================================================
# FEATURE TYPES
# ============================================================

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


print(
    "Numeric features:",
    len(numeric_features)
)

print(
    "Categorical features:",
    len(categorical_features)
)


# ============================================================
# MODEL FACTORY
# ============================================================

def create_minutes_model():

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


    regressor = (
        HistGradientBoostingRegressor(

            learning_rate=0.05,

            max_iter=300,

            max_leaf_nodes=20,

            l2_regularization=1.0,

            random_state=42
        )
    )


    return Pipeline(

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


# ============================================================
# UNIQUE CALENDAR DATES
# ============================================================

unique_dates = (

    data[
        "game_date"
    ]
    .dt.normalize()
    .drop_duplicates()
    .sort_values()
    .tolist()
)


number_of_dates = len(
    unique_dates
)


initial_date_count = max(

    1,

    int(
        number_of_dates
        *
        INITIAL_TRAIN_FRACTION
    )
)


block_date_count = max(

    1,

    int(
        number_of_dates
        *
        PREDICTION_BLOCK_FRACTION
    )
)


print()
print("WALK-FORWARD SETUP")
print("=" * 75)


print(
    "Unique game dates:",
    number_of_dates
)

print(
    "Initial training dates:",
    initial_date_count
)

print(
    "Prediction dates per block:",
    block_date_count
)


# ============================================================
# STORAGE
# ============================================================

oof_predictions = pd.Series(

    index=data.index,

    dtype=float
)


fold_numbers = pd.Series(

    index=data.index,

    dtype="Int64"
)


# ============================================================
# WALK FORWARD
# ============================================================

date_cursor = (
    initial_date_count
)

fold = 1


while date_cursor < number_of_dates:

    block_end = min(

        date_cursor
        +
        block_date_count,

        number_of_dates
    )


    prediction_dates = (
        unique_dates[
            date_cursor:
            block_end
        ]
    )


    prediction_start = (
        prediction_dates[0]
    )


    prediction_end = (
        prediction_dates[-1]
    )


    # --------------------------------------------------------
    # CRITICAL NO-LEAKAGE RULE
    #
    # Model can only train on dates STRICTLY before
    # the first date being predicted in this block.
    # --------------------------------------------------------

    train_mask = (

        data[
            "game_date"
        ].dt.normalize()

        <
        prediction_start
    )


    prediction_mask = (

        data[
            "game_date"
        ].dt.normalize()

        >=
        prediction_start
    ) & (

        data[
            "game_date"
        ].dt.normalize()

        <=
        prediction_end
    )


    train_data = (
        data.loc[
            train_mask
        ]
    )


    prediction_data = (
        data.loc[
            prediction_mask
        ]
    )


    print()
    print(
        f"FOLD {fold}"
    )

    print(
        "-" * 75
    )


    print(
        "Training rows:",
        len(train_data)
    )


    print(
        "Prediction rows:",
        len(prediction_data)
    )


    print(
        "Training through:",
        train_data[
            "game_date"
        ].max().date()
    )


    print(
        "Predicting:",
        prediction_start.date(),
        "through",
        prediction_end.date()
    )


    # ========================================================
    # X / Y
    # ========================================================

    X_train = train_data[
        feature_columns
    ]


    y_train = train_data[
        TARGET
    ].astype(float)


    X_prediction = (
        prediction_data[
            feature_columns
        ]
    )


    y_prediction = (
        prediction_data[
            TARGET
        ].astype(float)
    )


    # ========================================================
    # TRAIN FRESH MODEL
    # ========================================================

    model = create_minutes_model()


    model.fit(
        X_train,
        y_train
    )


    predictions = model.predict(
        X_prediction
    )


    # ========================================================
    # SAVE OUT-OF-SAMPLE PREDICTIONS
    # ========================================================

    oof_predictions.loc[
        prediction_data.index
    ] = predictions


    fold_numbers.loc[
        prediction_data.index
    ] = fold


    # ========================================================
    # FOLD METRICS
    # ========================================================

    fold_mae = mean_absolute_error(
        y_prediction,
        predictions
    )


    fold_rmse = (
        mean_squared_error(
            y_prediction,
            predictions
        )
        ** 0.5
    )


    print(
        "Fold MAE:",
        round(
            fold_mae,
            3
        ),
        "minutes"
    )


    print(
        "Fold RMSE:",
        round(
            fold_rmse,
            3
        )
    )


    # Free memory before next model.
    del model

    gc.collect()


    fold += 1

    date_cursor = block_end


# ============================================================
# KEEP ONLY TRUE WALK-FORWARD PREDICTIONS
# ============================================================

available_mask = (
    oof_predictions.notna()
)


predicted_data = (

    data.loc[
        available_mask
    ]
    .copy()
)


predicted_data[
    "expected_minutes"
] = (

    oof_predictions.loc[
        available_mask
    ].values
)


predicted_data[
    "minutes_prediction_fold"
] = (

    fold_numbers.loc[
        available_mask
    ].values
)


print()
print("=" * 75)
print("WALK-FORWARD GENERATION COMPLETE")
print("=" * 75)


print(
    "Rows with leakage-safe expected minutes:",
    len(predicted_data)
)


print(
    "Warm-up rows excluded:",
    len(data)
    -
    len(predicted_data)
)


print(
    "Coverage:",
    round(
        len(predicted_data)
        /
        len(data)
        *
        100,
        2
    ),
    "%"
)


# ============================================================
# OVERALL EXPECTED-MINUTES METRICS
# ============================================================

actual_minutes = (
    predicted_data[
        TARGET
    ].astype(float)
)


expected_minutes = (
    predicted_data[
        "expected_minutes"
    ].astype(float)
)


baseline_minutes = (
    predicted_data[
        "last10_minutes"
    ].astype(float)
)


walkforward_mae = mean_absolute_error(
    actual_minutes,
    expected_minutes
)


walkforward_rmse = (
    mean_squared_error(
        actual_minutes,
        expected_minutes
    )
    ** 0.5
)


walkforward_r2 = r2_score(
    actual_minutes,
    expected_minutes
)


baseline_mae = mean_absolute_error(
    actual_minutes,
    baseline_minutes
)


improvement = (
    baseline_mae
    -
    walkforward_mae
)


percent_improvement = (

    improvement
    /
    baseline_mae
    *
    100
)


print()
print("EXPECTED-MINUTES WALK-FORWARD RESULTS")
print("=" * 75)


print(
    "Walk-forward MAE:",
    round(
        walkforward_mae,
        3
    ),
    "minutes"
)


print(
    "Walk-forward RMSE:",
    round(
        walkforward_rmse,
        3
    )
)


print(
    "Walk-forward R²:",
    round(
        walkforward_r2,
        4
    )
)


print()
print(
    "Last-10 minutes baseline MAE:",
    round(
        baseline_mae,
        3
    )
)


print(
    "Improvement:",
    round(
        improvement,
        3
    ),
    "minutes"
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
# SAVE PREDICTION AUDIT FILE
# ============================================================

prediction_audit = pd.DataFrame(

    {

        "game_date":
            predicted_data[
                "game_date"
            ].values,

        "player_id":
            predicted_data[
                "player_id"
            ].values,

        "actual_minutes":
            actual_minutes.values,

        "expected_minutes":
            expected_minutes.values,

        "last10_minutes":
            baseline_minutes.values,

        "fold":
            predicted_data[
                "minutes_prediction_fold"
            ].values
    }
)


prediction_audit[
    "absolute_error"
] = (

    prediction_audit[
        "actual_minutes"
    ]

    -

    prediction_audit[
        "expected_minutes"
    ]

).abs()


prediction_audit.to_csv(

    PREDICTIONS_FILE,

    index=False
)


# ============================================================
# BUILD POINTS-MODEL V4 DATASET
# ============================================================

# CRITICAL:
# Actual target_minutes MUST NOT enter the points model.
# It is the real minutes played in the target game and
# would be direct leakage.

v4_dataset = (
    predicted_data
    .drop(
        columns=[
            "target_minutes",
            "minutes_prediction_fold"
        ]
    )
    .copy()
)


v4_dataset.to_csv(

    OUTPUT_FILE,

    index=False
)


# ============================================================
# FINAL AUDIT
# ============================================================

print()
print("V4 POINTS DATASET")
print("=" * 75)


print(
    "Rows:",
    len(v4_dataset)
)


print(
    "Columns:",
    len(v4_dataset.columns)
)


print(
    "expected_minutes present:",
    (
        "expected_minutes"
        in
        v4_dataset.columns
    )
)


print(
    "target_minutes removed:",
    (
        "target_minutes"
        not in
        v4_dataset.columns
    )
)


print()
print(
    "Predictions saved as:",
    PREDICTIONS_FILE
)


print(
    "V4 dataset saved as:",
    OUTPUT_FILE
)


print()
print(
    "NO-LEAKAGE WALK-FORWARD "
    "EXPECTED MINUTES COMPLETE ✅"
)