import os
import joblib
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from sklearn.ensemble import RandomForestRegressor

from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)


# -----------------------------------
# SETTINGS
# -----------------------------------

DATA_FILE = "training_dataset.csv"

TARGET = "target_points"

MODEL_FOLDER = "models"

MODEL_FILE = os.path.join(
    MODEL_FOLDER,
    "points_regression_model.joblib"
)

TEST_PERCENT = 0.20


# -----------------------------------
# LOAD DATA
# -----------------------------------

if not os.path.exists(DATA_FILE):

    raise FileNotFoundError(
        f"{DATA_FILE} was not found."
    )


print()
print("LOADING TRAINING DATA")
print("=" * 60)


data = pd.read_csv(
    DATA_FILE
)


data["game_date"] = pd.to_datetime(
    data["game_date"]
)


# IMPORTANT:
# Keep games in chronological order.
data = (
    data
    .sort_values("game_date")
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


# -----------------------------------
# REMOVE TARGET LEAKAGE
# -----------------------------------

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
    + ["game_date"]
)


feature_columns = [
    column
    for column in data.columns
    if column not in drop_columns
]


X = data[
    feature_columns
].copy()


y = data[
    TARGET
].astype(float)


# -----------------------------------
# TIME-BASED TRAIN / TEST SPLIT
# -----------------------------------

split_index = int(
    len(data)
    * (1 - TEST_PERCENT)
)


X_train = X.iloc[
    :split_index
].copy()


X_test = X.iloc[
    split_index:
].copy()


y_train = y.iloc[
    :split_index
].copy()


y_test = y.iloc[
    split_index:
].copy()


train_dates = data[
    "game_date"
].iloc[
    :split_index
]


test_dates = data[
    "game_date"
].iloc[
    split_index:
]


print()
print("TIME-BASED SPLIT")
print("=" * 60)


print(
    "Training rows:",
    len(X_train)
)

print(
    "Testing rows:",
    len(X_test)
)


print(
    "Training period:",
    train_dates.min().date(),
    "to",
    train_dates.max().date()
)


print(
    "Testing period:",
    test_dates.min().date(),
    "to",
    test_dates.max().date()
)


# -----------------------------------
# FEATURE TYPES
# -----------------------------------

categorical_features = [
    column
    for column in [
        "player_id",
        "team_id",
        "opponent_team_id",
        "season"
    ]
    if column in X.columns
]


numeric_features = [
    column
    for column in X.columns
    if column not in categorical_features
]


print()
print("MODEL INPUTS")
print("=" * 60)


print(
    "Numeric features:",
    len(numeric_features)
)

print(
    "Categorical features:",
    len(categorical_features)
)


# -----------------------------------
# NUMERIC PREPROCESSING
# -----------------------------------

numeric_pipeline = Pipeline(
    steps=[
        (
            "missing_values",
            SimpleImputer(
                strategy="median"
            )
        )
    ]
)


# -----------------------------------
# CATEGORICAL PREPROCESSING
# -----------------------------------

categorical_pipeline = Pipeline(
    steps=[
        (
            "missing_values",
            SimpleImputer(
                strategy="most_frequent"
            )
        ),

        (
            "one_hot",
            OneHotEncoder(
                handle_unknown="ignore"
            )
        )
    ]
)


# -----------------------------------
# COMBINE PROCESSING
# -----------------------------------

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


# -----------------------------------
# RANDOM FOREST MODEL
# -----------------------------------

model = Pipeline(
    steps=[
        (
            "preprocessor",
            preprocessor
        ),

        (
            "regressor",
            RandomForestRegressor(
                n_estimators=300,
                min_samples_leaf=3,
                max_features="sqrt",
                random_state=42,
                n_jobs=-1
            )
        )
    ]
)


# -----------------------------------
# TRAIN
# -----------------------------------

print()
print("TRAINING POINTS MODEL...")


model.fit(
    X_train,
    y_train
)


print(
    "POINTS MODEL TRAINED ✅"
)


# -----------------------------------
# PREDICT UNSEEN GAMES
# -----------------------------------

predictions = model.predict(
    X_test
)


# -----------------------------------
# MODEL METRICS
# -----------------------------------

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


# -----------------------------------
# SIMPLE BASELINE
#
# Just predict last-10 PPG.
# -----------------------------------

baseline_predictions = (
    X_test[
        "last10_ppg"
    ]
    .fillna(
        X_train[
            "last10_ppg"
        ].median()
    )
)


baseline_mae = mean_absolute_error(
    y_test,
    baseline_predictions
)


baseline_rmse = (
    mean_squared_error(
        y_test,
        baseline_predictions
    )
    ** 0.5
)


baseline_r2 = r2_score(
    y_test,
    baseline_predictions
)


# -----------------------------------
# RESULTS
# -----------------------------------

print()
print("CONTINUOUS POINTS MODEL RESULTS")
print("=" * 60)


print()
print("MACHINE LEARNING MODEL")
print("-" * 60)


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
    ),
    "points"
)


print(
    "R²:",
    round(
        r2,
        4
    )
)


print()
print("LAST-10 PPG BASELINE")
print("-" * 60)


print(
    "MAE:",
    round(
        baseline_mae,
        3
    ),
    "points"
)


print(
    "RMSE:",
    round(
        baseline_rmse,
        3
    ),
    "points"
)


print(
    "R²:",
    round(
        baseline_r2,
        4
    )
)


# -----------------------------------
# IMPROVEMENT
# -----------------------------------

mae_improvement = (
    baseline_mae
    -
    mae
)


print()
print("IMPROVEMENT")
print("=" * 60)


print(
    "MAE improvement vs baseline:",
    round(
        mae_improvement,
        3
    ),
    "points"
)


if mae < baseline_mae:

    print(
        "ML model beats last-10 PPG baseline ✅"
    )

else:

    print(
        "⚠️ ML model does NOT beat baseline yet."
    )


# -----------------------------------
# SAMPLE PREDICTIONS
# -----------------------------------

preview = data.iloc[
    split_index:
][
    [
        "game_date",
        "player_id",
        "opponent_team_id",
        "target_points"
    ]
].copy()


preview[
    "predicted_points"
] = predictions


preview[
    "last10_baseline"
] = baseline_predictions.values


preview[
    "absolute_error"
] = abs(
    preview[
        "target_points"
    ]
    -
    preview[
        "predicted_points"
    ]
)


preview[
    "predicted_points"
] = (
    preview[
        "predicted_points"
    ]
    .round(1)
)


preview[
    "last10_baseline"
] = (
    preview[
        "last10_baseline"
    ]
    .round(1)
)


preview[
    "absolute_error"
] = (
    preview[
        "absolute_error"
    ]
    .round(1)
)


print()
print("SAMPLE UNSEEN-GAME PREDICTIONS")
print("=" * 60)


print(
    preview.tail(20).to_string(
        index=False
    )
)


# -----------------------------------
# ERROR BY PLAYER SCORING LEVEL
# -----------------------------------

preview[
    "scoring_group"
] = pd.cut(
    preview[
        "target_points"
    ],
    bins=[
        -1,
        9,
        19,
        29,
        39,
        100
    ],
    labels=[
        "0-9",
        "10-19",
        "20-29",
        "30-39",
        "40+"
    ]
)


group_errors = (
    preview
    .groupby(
        "scoring_group",
        observed=False
    )
    .agg(
        games=(
            "target_points",
            "size"
        ),

        average_actual_points=(
            "target_points",
            "mean"
        ),

        average_prediction=(
            "predicted_points",
            "mean"
        ),

        average_absolute_error=(
            "absolute_error",
            "mean"
        )
    )
)


print()
print("ERROR BY SCORING RANGE")
print("=" * 60)


print(
    group_errors.round(2)
)


# -----------------------------------
# SAVE TEST PREDICTIONS
# -----------------------------------

preview.to_csv(
    "points_model_predictions.csv",
    index=False
)


# -----------------------------------
# SAVE MODEL
# -----------------------------------

os.makedirs(
    MODEL_FOLDER,
    exist_ok=True
)


joblib.dump(
    {
        "model":
            model,

        "feature_columns":
            feature_columns,

        "target":
            TARGET
    },
    MODEL_FILE
)


print()
print("MODEL SAVED ✅")


print(
    "Saved as:",
    MODEL_FILE
)


print(
    "Predictions saved as:",
    "points_model_predictions.csv"
)


print()
print("IMPORTANT:")
print(
    "This model predicts expected points."
)

print(
    "We still need probability calibration"
)

print(
    "before comparing it with market prices."
)