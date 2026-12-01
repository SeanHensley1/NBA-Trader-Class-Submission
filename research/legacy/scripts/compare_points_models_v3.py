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


# ============================================================
# SETTINGS
# ============================================================

DATA_FILE = "training_dataset_v3.csv"

RESULTS_FILE = (
    "points_model_comparison_v3.csv"
)

PREDICTIONS_FILE = (
    "best_points_model_predictions_v3.csv"
)

MODEL_FILE = (
    "models/best_points_model_v3.joblib"
)

TARGET = "target_points"

TEST_PERCENT = 0.20


# Our fair expanded-data benchmark from the ablation test.
V2_BASIC_BENCHMARK_MAE = 4.681


# ============================================================
# CHECK DATA
# ============================================================

if not os.path.exists(DATA_FILE):

    raise FileNotFoundError(
        f"{DATA_FILE} was not found."
    )


os.makedirs(
    "models",
    exist_ok=True
)


# ============================================================
# LOAD DATA
# ============================================================

print()
print("V3 POINTS MODEL TOURNAMENT")
print("=" * 70)


data = pd.read_csv(
    DATA_FILE
)


data["game_date"] = pd.to_datetime(
    data["game_date"]
)


# IMPORTANT:
# Chronological ordering.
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

print(
    "Total columns:",
    len(data.columns)
)


# ============================================================
# REMOVE TARGET LEAKAGE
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


feature_columns = [

    column

    for column in data.columns

    if column not in drop_columns
]


print(
    "Model input features:",
    len(feature_columns)
)


# ============================================================
# TARGET
# ============================================================

X = data[
    feature_columns
].copy()


y = data[
    TARGET
].astype(float)


# ============================================================
# CHRONOLOGICAL 80 / 20 SPLIT
# ============================================================

split_index = int(
    len(data)
    *
    (1 - TEST_PERCENT)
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


test_dates = data[
    "game_date"
].iloc[
    split_index:
].copy()


print()
print("TIME-BASED SPLIT")
print("=" * 70)


print(
    "Training rows:",
    len(X_train)
)

print(
    "Testing rows:",
    len(X_test)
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
    X_test[
        "last10_ppg"
    ]
    .astype(float)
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
print("LAST-10 PPG BASELINE")
print("=" * 70)


print(
    "MAE:",
    round(
        baseline_mae,
        3
    )
)

print(
    "RMSE:",
    round(
        baseline_rmse,
        3
    )
)

print(
    "R²:",
    round(
        baseline_r2,
        4
    )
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


print()
print("FEATURE TYPES")
print("=" * 70)


print(
    "Numeric:",
    len(numeric_features)
)

print(
    "Categorical:",
    len(categorical_features)
)


# ============================================================
# PREPROCESSING
# ============================================================

numeric_pipeline = Pipeline(

    steps=[

        (
            "imputer",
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
            "imputer",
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


# ============================================================
# MODELS
# ============================================================

models = {

    "Ridge":
        Ridge(
            alpha=10.0
        ),


    "Random Forest":
        RandomForestRegressor(

            n_estimators=300,

            max_depth=14,

            min_samples_leaf=4,

            max_features=0.7,

            random_state=42,

            n_jobs=-1
        ),


    "Extra Trees":
        ExtraTreesRegressor(

            n_estimators=300,

            max_depth=16,

            min_samples_leaf=3,

            max_features=0.8,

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


    "Hist Gradient Boosting":
        HistGradientBoostingRegressor(

            learning_rate=0.05,

            max_iter=300,

            max_leaf_nodes=20,

            l2_regularization=1.0,

            random_state=42
        )
}


# ============================================================
# TRAIN MODELS
# ============================================================

results = []

best_model = None

best_model_name = None

best_predictions = None

best_mae = float("inf")


for model_name, regressor in models.items():

    print()
    print(
        "TRAINING:",
        model_name
    )

    print(
        "-" * 70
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


    baseline_improvement = (
        baseline_mae
        -
        mae
    )


    v2_improvement = (
        V2_BASIC_BENCHMARK_MAE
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
        "Improvement vs last-10 baseline:",
        round(
            baseline_improvement,
            3
        ),
        "points"
    )


    print(
        "Improvement vs V2 benchmark:",
        round(
            v2_improvement,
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

            "improvement_vs_last10":
                baseline_improvement,

            "improvement_vs_v2":
                v2_improvement
        }
    )


    if mae < best_mae:

        best_mae = mae

        best_model = model

        best_model_name = (
            model_name
        )

        best_predictions = (
            predictions.copy()
        )


# ============================================================
# LEADERBOARD
# ============================================================

results_df = pd.DataFrame(
    results
)


results_df = (
    results_df
    .sort_values(
        "mae"
    )
    .reset_index(
        drop=True
    )
)


results_df.to_csv(
    RESULTS_FILE,
    index=False
)


print()
print("V3 MODEL LEADERBOARD")
print("=" * 70)


for rank, row in results_df.iterrows():

    print(

        f"{rank + 1}. "
        f"{row['model']}"

        f" | MAE "
        f"{row['mae']:.3f}"

        f" | RMSE "
        f"{row['rmse']:.3f}"

        f" | R² "
        f"{row['r2']:.4f}"
    )


# ============================================================
# SAVE BEST MODEL
# ============================================================

joblib.dump(
    best_model,
    MODEL_FILE
)


# ============================================================
# SAVE BEST PREDICTIONS
# ============================================================

prediction_output = pd.DataFrame(
    {
        "game_date":
            test_dates.values,

        "player_id":
            data[
                "player_id"
            ].iloc[
                split_index:
            ].values,

        "actual_points":
            y_test.values,

        "predicted_points":
            best_predictions,

        "last10_ppg":
            baseline_predictions.values
    }
)


prediction_output[
    "absolute_error"
] = (

    prediction_output[
        "actual_points"
    ]

    -

    prediction_output[
        "predicted_points"
    ]

).abs()


prediction_output.to_csv(
    PREDICTIONS_FILE,
    index=False
)


# ============================================================
# FINAL RESULTS
# ============================================================

best_result = (
    results_df.iloc[0]
)


v3_vs_v2 = (
    V2_BASIC_BENCHMARK_MAE
    -
    best_mae
)


v3_vs_last10 = (
    baseline_mae
    -
    best_mae
)


print()
print()
print("V3 WINNER")
print("=" * 70)


print(
    "Best model:",
    best_model_name
)


print(
    "Best MAE:",
    round(
        best_mae,
        3
    ),
    "points"
)


print(
    "Best RMSE:",
    round(
        best_result[
            "rmse"
        ],
        3
    ),
    "points"
)


print(
    "Best R²:",
    round(
        best_result[
            "r2"
        ],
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
        v3_vs_last10,
        3
    ),
    "points"
)


print()
print("V2 BASIC VS V3")
print("=" * 70)


print(
    "V2 benchmark MAE:",
    V2_BASIC_BENCHMARK_MAE
)


print(
    "New V3 best MAE:",
    round(
        best_mae,
        3
    )
)


print(
    "V3 improvement over V2:",
    round(
        v3_vs_v2,
        3
    ),
    "points"
)


if v3_vs_v2 > 0.10:

    print()
    print(
        "V3 CONTEXT FEATURES "
        "MEANINGFULLY IMPROVED "
        "THE MODEL ✅"
    )


elif v3_vs_v2 > 0:

    print()
    print(
        "V3 improved the model, "
        "but the gain is small ⚠️"
    )


else:

    print()
    print(
        "V3 DID NOT BEAT "
        "THE V2 BENCHMARK ❌"
    )


if best_mae < baseline_mae:

    print(
        "V3 winner also beats "
        "last-10 PPG baseline ✅"
    )

else:

    print(
        "V3 winner does NOT beat "
        "last-10 PPG baseline ❌"
    )


print()
print(
    "V3 MODEL SAVED ✅"
)


print(
    "Best model saved as:",
    MODEL_FILE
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
    "V3 TOURNAMENT COMPLETE ✅"
)