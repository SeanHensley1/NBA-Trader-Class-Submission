import os
import joblib
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression

from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    log_loss,
    roc_auc_score
)


# -----------------------------------
# SETTINGS
# -----------------------------------

DATA_FILE = "training_dataset.csv"

TARGET = "target_25_plus"

MODEL_FOLDER = "models"

MODEL_FILE = os.path.join(
    MODEL_FOLDER,
    "points_25_plus_model.joblib"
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

print(
    "LOADING TRAINING DATA"
)

print(
    "=" * 60
)


data = pd.read_csv(
    DATA_FILE
)


data["game_date"] = pd.to_datetime(
    data["game_date"]
)


# Sort chronologically.
# We NEVER randomly shuffle sports history.
data = data.sort_values(
    "game_date"
).reset_index(
    drop=True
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

# These are outcomes from the game
# we are trying to predict.
# The model must NEVER see them as inputs.

target_columns = [
    "target_points",
    "target_rebounds",
    "target_assists",
    "target_threes",
    "target_20_plus",
    "target_25_plus",
    "target_30_plus"
]


# game_date is used to split chronologically,
# but not fed directly into the model.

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
].astype(int)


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

print(
    "TIME-BASED SPLIT"
)

print(
    "=" * 60
)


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

# IDs represent categories,
# not actual numerical quantities.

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

print(
    "MODEL INPUTS"
)

print(
    "=" * 60
)


print(
    "Numerical features:",
    len(numeric_features)
)

print(
    "Categorical features:",
    len(categorical_features)
)


# -----------------------------------
# NUMERIC PROCESSING
# -----------------------------------

numeric_pipeline = Pipeline(
    steps=[
        (
            "missing_values",
            SimpleImputer(
                strategy="median"
            )
        ),

        (
            "scaler",
            StandardScaler()
        )
    ]
)


# -----------------------------------
# CATEGORICAL PROCESSING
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
# LOGISTIC REGRESSION MODEL
# -----------------------------------

model = Pipeline(
    steps=[
        (
            "preprocessor",
            preprocessor
        ),

        (
            "classifier",
            LogisticRegression(
                max_iter=2000
            )
        )
    ]
)


# -----------------------------------
# TRAIN
# -----------------------------------

print()

print(
    "TRAINING MODEL..."
)


model.fit(
    X_train,
    y_train
)


print(
    "MODEL TRAINED ✅"
)


# -----------------------------------
# PREDICT TEST GAMES
# -----------------------------------

probabilities = model.predict_proba(
    X_test
)[:, 1]


predictions = (
    probabilities >= 0.50
).astype(int)


# -----------------------------------
# METRICS
# -----------------------------------

accuracy = accuracy_score(
    y_test,
    predictions
)


brier = brier_score_loss(
    y_test,
    probabilities
)


logloss = log_loss(
    y_test,
    probabilities
)


auc = roc_auc_score(
    y_test,
    probabilities
)


# -----------------------------------
# SIMPLE BASELINE
# -----------------------------------

positive_rate = (
    y_train.mean()
)


baseline_prediction = int(
    positive_rate >= 0.50
)


baseline_accuracy = (
    y_test
    ==
    baseline_prediction
).mean()


baseline_probabilities = [
    positive_rate
] * len(y_test)


baseline_brier = brier_score_loss(
    y_test,
    baseline_probabilities
)


# -----------------------------------
# RESULTS
# -----------------------------------

print()

print(
    "FIRST MODEL RESULTS"
)

print(
    "=" * 60
)


print(
    "Target:",
    "Player scores 25+ points"
)


print()

print(
    "25+ rate in training data:",
    round(
        positive_rate * 100,
        2
    ),
    "%"
)


print()

print(
    "MODEL"
)

print(
    "-" * 60
)


print(
    "Accuracy:",
    round(
        accuracy * 100,
        2
    ),
    "%"
)


print(
    "Brier score:",
    round(
        brier,
        4
    )
)


print(
    "Log loss:",
    round(
        logloss,
        4
    )
)


print(
    "ROC AUC:",
    round(
        auc,
        4
    )
)


print()

print(
    "BASELINE"
)

print(
    "-" * 60
)


print(
    "Baseline accuracy:",
    round(
        baseline_accuracy * 100,
        2
    ),
    "%"
)


print(
    "Baseline Brier score:",
    round(
        baseline_brier,
        4
    )
)


# -----------------------------------
# CALIBRATION CHECK
# -----------------------------------

results = pd.DataFrame(
    {
        "actual": y_test.values,
        "probability": probabilities
    }
)


results["probability_bucket"] = pd.cut(
    results["probability"],
    bins=[
        0.0,
        0.1,
        0.2,
        0.3,
        0.4,
        0.5,
        0.6,
        0.7,
        0.8,
        0.9,
        1.0
    ],
    include_lowest=True
)


calibration = (
    results
    .groupby(
        "probability_bucket",
        observed=False
    )
    .agg(
        predictions=("actual", "size"),
        actual_rate=("actual", "mean"),
        average_prediction=(
            "probability",
            "mean"
        )
    )
)


print()

print(
    "CALIBRATION CHECK"
)

print(
    "=" * 60
)


print(
    calibration
)


# -----------------------------------
# SHOW SOME TEST PREDICTIONS
# -----------------------------------

preview = data.iloc[
    split_index:
][
    [
        "game_date",
        "player_id",
        "opponent_team_id",
        TARGET
    ]
].copy()


preview[
    "predicted_probability"
] = probabilities


preview[
    "predicted_probability"
] = (
    preview[
        "predicted_probability"
    ]
    * 100
).round(1)


print()

print(
    "SAMPLE UNSEEN-GAME PREDICTIONS"
)

print(
    "=" * 60
)


print(
    preview.tail(15).to_string(
        index=False
    )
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
        "model": model,
        "feature_columns": feature_columns,
        "target": TARGET
    },
    MODEL_FILE
)


print()

print(
    "MODEL SAVED ✅"
)

print(
    "Saved as:",
    MODEL_FILE
)


print()

print(
    "IMPORTANT:"
)

print(
    "This is our BASELINE model."
)

print(
    "We have not connected it to real money."
)