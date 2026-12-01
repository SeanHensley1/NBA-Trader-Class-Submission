import os
import joblib
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import (
    OneHotEncoder,
    StandardScaler
)
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from sklearn.linear_model import Ridge

from sklearn.ensemble import (
    RandomForestRegressor,
    ExtraTreesRegressor,
    GradientBoostingRegressor,
    HistGradientBoostingRegressor
)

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

TEST_PERCENT = 0.20

MODEL_FOLDER = "models"

BEST_MODEL_FILE = os.path.join(
    MODEL_FOLDER,
    "best_points_model.joblib"
)

RESULTS_FILE = (
    "points_model_comparison.csv"
)


# -----------------------------------
# LOAD DATA
# -----------------------------------

if not os.path.exists(DATA_FILE):

    raise FileNotFoundError(
        f"{DATA_FILE} was not found."
    )


print()
print(
    "NBA POINTS MODEL TOURNAMENT"
)

print(
    "=" * 65
)


data = pd.read_csv(
    DATA_FILE
)


data["game_date"] = pd.to_datetime(
    data["game_date"]
)


# IMPORTANT:
# Oldest games first.
# No random shuffle.
data = (
    data
    .sort_values("game_date")
    .reset_index(drop=True)
)


print(
    "Total rows:",
    len(data)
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
# TIME-BASED SPLIT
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


print()
print(
    "TRAIN / TEST SPLIT"
)

print(
    "=" * 65
)


print(
    "Training games:",
    len(X_train)
)

print(
    "Unseen test games:",
    len(X_test)
)


print(
    "Train through:",
    data[
        "game_date"
    ].iloc[
        split_index - 1
    ].date()
)


print(
    "Test begins:",
    data[
        "game_date"
    ].iloc[
        split_index
    ].date()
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


# -----------------------------------
# CREATE PREPROCESSOR
# -----------------------------------

def make_preprocessor():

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


    return ColumnTransformer(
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
# MODELS TO TEST
# -----------------------------------

models = {

    "Ridge Regression":
        Ridge(
            alpha=10.0
        ),

    "Random Forest":
        RandomForestRegressor(
            n_estimators=300,
            min_samples_leaf=3,
            max_features="sqrt",
            random_state=42,
            n_jobs=-1
        ),

    "Extra Trees":
        ExtraTreesRegressor(
            n_estimators=300,
            min_samples_leaf=3,
            max_features="sqrt",
            random_state=42,
            n_jobs=-1
        ),

    "Gradient Boosting":
        GradientBoostingRegressor(
            n_estimators=250,
            learning_rate=0.03,
            max_depth=2,
            loss="huber",
            random_state=42
        ),

    "Histogram Gradient Boosting":
        HistGradientBoostingRegressor(
            learning_rate=0.05,
            max_iter=300,
            max_leaf_nodes=20,
            l2_regularization=1.0,
            random_state=42
        )
}


# -----------------------------------
# LAST-10 BASELINE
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


print()
print(
    "BASELINE"
)

print(
    "=" * 65
)


print(
    "Last-10 PPG MAE:",
    round(
        baseline_mae,
        3
    )
)


print(
    "Last-10 PPG RMSE:",
    round(
        baseline_rmse,
        3
    )
)


print(
    "Last-10 PPG R²:",
    round(
        baseline_r2,
        4
    )
)


# -----------------------------------
# TRAIN EVERY MODEL
# -----------------------------------

results = []

trained_models = {}


for model_name, regressor in models.items():

    print()
    print(
        "TRAINING:",
        model_name
    )

    print(
        "-" * 65
    )


    pipeline = Pipeline(
        steps=[
            (
                "preprocessor",
                make_preprocessor()
            ),

            (
                "regressor",
                regressor
            )
        ]
    )


    pipeline.fit(
        X_train,
        y_train
    )


    predictions = pipeline.predict(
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


    improvement = (
        baseline_mae
        -
        mae
    )


    print(
        "MAE:",
        round(
            mae,
            3
        )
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
        "MAE improvement vs baseline:",
        round(
            improvement,
            3
        )
    )


    results.append(
        {
            "model":
                model_name,

            "mae":
                mae,

            "rmse":
                rmse,

            "r2":
                r2,

            "mae_improvement_vs_last10":
                improvement
        }
    )


    trained_models[
        model_name
    ] = pipeline


# -----------------------------------
# LEADERBOARD
# -----------------------------------

results_df = pd.DataFrame(
    results
)


results_df = (
    results_df
    .sort_values(
        "mae",
        ascending=True
    )
    .reset_index(
        drop=True
    )
)


print()
print(
    "MODEL LEADERBOARD"
)

print(
    "=" * 65
)


display_results = (
    results_df.copy()
)


display_results[
    "mae"
] = (
    display_results[
        "mae"
    ].round(3)
)


display_results[
    "rmse"
] = (
    display_results[
        "rmse"
    ].round(3)
)


display_results[
    "r2"
] = (
    display_results[
        "r2"
    ].round(4)
)


display_results[
    "mae_improvement_vs_last10"
] = (
    display_results[
        "mae_improvement_vs_last10"
    ].round(3)
)


print(
    display_results.to_string(
        index=False
    )
)


# -----------------------------------
# IDENTIFY WINNER
# -----------------------------------

winner_name = (
    results_df.iloc[0][
        "model"
    ]
)


winner_mae = (
    results_df.iloc[0][
        "mae"
    ]
)


winner_improvement = (
    baseline_mae
    -
    winner_mae
)


best_model = (
    trained_models[
        winner_name
    ]
)


print()
print(
    "WINNER"
)

print(
    "=" * 65
)


print(
    "Best model:",
    winner_name
)


print(
    "Best MAE:",
    round(
        winner_mae,
        3
    ),
    "points"
)


print(
    "Last-10 baseline MAE:",
    round(
        baseline_mae,
        3
    ),
    "points"
)


print(
    "Improvement:",
    round(
        winner_improvement,
        3
    ),
    "points"
)


if winner_mae < baseline_mae:

    print()
    print(
        "WINNER BEATS BASELINE ✅"
    )

else:

    print()
    print(
        "⚠️ NO MODEL BEATS THE"
        " LAST-10 BASELINE YET."
    )


# -----------------------------------
# SAVE LEADERBOARD
# -----------------------------------

results_df.to_csv(
    RESULTS_FILE,
    index=False
)


# -----------------------------------
# SAVE WINNER
# -----------------------------------

os.makedirs(
    MODEL_FOLDER,
    exist_ok=True
)


joblib.dump(
    {
        "model":
            best_model,

        "model_name":
            winner_name,

        "feature_columns":
            feature_columns,

        "target":
            TARGET,

        "test_mae":
            winner_mae,

        "baseline_mae":
            baseline_mae
    },
    BEST_MODEL_FILE
)


print()
print(
    "BEST MODEL SAVED ✅"
)


print(
    "Saved as:",
    BEST_MODEL_FILE
)


print(
    "Leaderboard saved as:",
    RESULTS_FILE
)


# -----------------------------------
# SAMPLE WINNER PREDICTIONS
# -----------------------------------

winner_predictions = (
    best_model.predict(
        X_test
    )
)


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
] = winner_predictions


preview[
    "last10_ppg"
] = baseline_predictions.values


preview[
    "model_error"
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
    "last10_ppg"
] = (
    preview[
        "last10_ppg"
    ]
    .round(1)
)


preview[
    "model_error"
] = (
    preview[
        "model_error"
    ]
    .round(1)
)


print()
print(
    "SAMPLE WINNER PREDICTIONS"
)

print(
    "=" * 65
)


print(
    preview.tail(20).to_string(
        index=False
    )
)


preview.to_csv(
    "best_points_model_predictions.csv",
    index=False
)


print()
print(
    "TOURNAMENT COMPLETE ✅"
)

print()
print(
    "Next step depends on whether"
)

print(
    "the winning model beats the baseline."
)