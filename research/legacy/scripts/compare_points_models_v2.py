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

DATA_FILE = "training_dataset_v2.csv"

TARGET = "target_points"

TEST_PERCENT = 0.20

MODEL_FOLDER = "models"

BEST_MODEL_FILE = os.path.join(
    MODEL_FOLDER,
    "best_points_model_v2.joblib"
)

RESULTS_FILE = (
    "points_model_comparison_v2.csv"
)

PREDICTIONS_FILE = (
    "best_points_model_predictions_v2.csv"
)


# -----------------------------------
# CHECK DATASET
# -----------------------------------

if not os.path.exists(DATA_FILE):

    raise FileNotFoundError(
        f"{DATA_FILE} was not found. "
        "Run build_dataset_v2.py first."
    )


# -----------------------------------
# LOAD DATA
# -----------------------------------

print()
print(
    "NBA ADVANCED MODEL TOURNAMENT V2"
)

print(
    "=" * 70
)


data = pd.read_csv(
    DATA_FILE
)


data["game_date"] = pd.to_datetime(
    data["game_date"]
)


# Never randomly shuffle sports history.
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


print(
    "Model input features:",
    len(feature_columns)
)


# -----------------------------------
# TIME-BASED TRAIN / TEST SPLIT
# -----------------------------------

split_index = int(
    len(data)
    * (1 - TEST_PERCENT)
)


X_train = (
    X.iloc[
        :split_index
    ]
    .copy()
)


X_test = (
    X.iloc[
        split_index:
    ]
    .copy()
)


y_train = (
    y.iloc[
        :split_index
    ]
    .copy()
)


y_test = (
    y.iloc[
        split_index:
    ]
    .copy()
)


train_dates = (
    data[
        "game_date"
    ]
    .iloc[
        :split_index
    ]
)


test_dates = (
    data[
        "game_date"
    ]
    .iloc[
        split_index:
    ]
)


print()
print(
    "TIME-BASED SPLIT"
)

print(
    "=" * 70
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
    "FEATURE TYPES"
)

print(
    "=" * 70
)


print(
    "Numeric features:",
    len(numeric_features)
)

print(
    "Categorical features:",
    len(categorical_features)
)


# -----------------------------------
# PREPROCESSOR
# -----------------------------------

def make_preprocessor():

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
# MODELS
# -----------------------------------

models = {

    "Ridge Regression":
        Ridge(
            alpha=10.0
        ),

    "Random Forest":
        RandomForestRegressor(
            n_estimators=350,
            min_samples_leaf=3,
            max_features="sqrt",
            random_state=42,
            n_jobs=-1
        ),

    "Extra Trees":
        ExtraTreesRegressor(
            n_estimators=350,
            min_samples_leaf=3,
            max_features="sqrt",
            random_state=42,
            n_jobs=-1
        ),

    "Gradient Boosting":
        GradientBoostingRegressor(
            n_estimators=300,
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
# LAST-10 PPG BASELINE
# -----------------------------------

if "last10_ppg" not in X_test.columns:

    raise ValueError(
        "last10_ppg is missing from the V2 dataset."
    )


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
    "LAST-10 PPG BASELINE"
)

print(
    "=" * 70
)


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
# TRAIN ALL MODELS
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
        "-" * 70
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
        ),
        "points"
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


display_results = (
    results_df.copy()
)


for column in [
    "mae",
    "rmse",
    "mae_improvement_vs_last10"
]:

    display_results[
        column
    ] = (
        display_results[
            column
        ].round(3)
    )


display_results[
    "r2"
] = (
    display_results[
        "r2"
    ].round(4)
)


print()
print(
    "V2 MODEL LEADERBOARD"
)

print(
    "=" * 70
)


print(
    display_results.to_string(
        index=False
    )
)


# -----------------------------------
# WINNER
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


winner_rmse = (
    results_df.iloc[0][
        "rmse"
    ]
)


winner_r2 = (
    results_df.iloc[0][
        "r2"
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
    "V2 WINNER"
)

print(
    "=" * 70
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
    "Best RMSE:",
    round(
        winner_rmse,
        3
    ),
    "points"
)


print(
    "Best R²:",
    round(
        winner_r2,
        4
    )
)


print()
print(
    "Last-10 baseline MAE:",
    round(
        baseline_mae,
        3
    ),
    "points"
)


print(
    "Improvement vs baseline:",
    round(
        winner_improvement,
        3
    ),
    "points"
)


# -----------------------------------
# COMPARE AGAINST OUR OLD V1 RECORD
# -----------------------------------

OLD_V1_BEST_MAE = 5.027


v1_improvement = (
    OLD_V1_BEST_MAE
    -
    winner_mae
)


print()
print(
    "V1 VS V2"
)

print(
    "=" * 70
)


print(
    "Old V1 best MAE:",
    OLD_V1_BEST_MAE
)


print(
    "New V2 best MAE:",
    round(
        winner_mae,
        3
    )
)


print(
    "V2 improvement over V1:",
    round(
        v1_improvement,
        3
    ),
    "points"
)


if winner_mae < OLD_V1_BEST_MAE:

    print()
    print(
        "ADVANCED FEATURES IMPROVED THE MODEL ✅"
    )

else:

    print()
    print(
        "⚠️ Advanced features did not improve"
        " MAE yet."
    )


if winner_mae < baseline_mae:

    print(
        "V2 winner also beats"
        " last-10 PPG baseline ✅"
    )

else:

    print(
        "⚠️ V2 winner does not beat"
        " last-10 baseline."
    )


# -----------------------------------
# SAVE LEADERBOARD
# -----------------------------------

results_df.to_csv(
    RESULTS_FILE,
    index=False
)


# -----------------------------------
# SAVE BEST MODEL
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

        "test_rmse":
            winner_rmse,

        "test_r2":
            winner_r2,

        "baseline_mae":
            baseline_mae,

        "old_v1_mae":
            OLD_V1_BEST_MAE
    },
    BEST_MODEL_FILE
)


# -----------------------------------
# WINNER PREDICTIONS
# -----------------------------------

winner_predictions = (
    best_model.predict(
        X_test
    )
)


preview = (
    data
    .iloc[
        split_index:
    ][
        [
            "game_date",
            "player_id",
            "opponent_team_id",
            "target_points"
        ]
    ]
    .copy()
)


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
    "baseline_error"
] = abs(
    preview[
        "target_points"
    ]
    -
    preview[
        "last10_ppg"
    ]
)


preview[
    "predicted_points"
] = (
    preview[
        "predicted_points"
    ].round(1)
)


preview[
    "last10_ppg"
] = (
    preview[
        "last10_ppg"
    ].round(1)
)


preview[
    "model_error"
] = (
    preview[
        "model_error"
    ].round(1)
)


preview[
    "baseline_error"
] = (
    preview[
        "baseline_error"
    ].round(1)
)


preview.to_csv(
    PREDICTIONS_FILE,
    index=False
)


# -----------------------------------
# SAVE OUTPUT
# -----------------------------------

print()
print(
    "V2 MODEL SAVED ✅"
)


print(
    "Best model saved as:",
    BEST_MODEL_FILE
)


print(
    "Leaderboard saved as:",
    RESULTS_FILE
)


print(
    "Predictions saved as:",
    PREDICTIONS_FILE
)


print()
print(
    "TOURNAMENT COMPLETE ✅"
)