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


# -----------------------------------
# SETTINGS
# -----------------------------------

DATA_FILE = "training_dataset_v2.csv"

TARGET = "target_points"

TEST_PERCENT = 0.20

OUTPUT_FILE = "ablation_results.csv"


# -----------------------------------
# CHECK DATA
# -----------------------------------

if not os.path.exists(DATA_FILE):

    raise FileNotFoundError(
        f"{DATA_FILE} was not found."
    )


# -----------------------------------
# LOAD DATA
# -----------------------------------

print()
print("ADVANCED FEATURE ABLATION TEST")
print("=" * 70)


data = pd.read_csv(
    DATA_FILE
)


data["game_date"] = pd.to_datetime(
    data["game_date"]
)


# Chronological order.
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


all_feature_columns = [
    column
    for column in data.columns
    if column not in drop_columns
]


# -----------------------------------
# IDENTIFY ADVANCED FEATURES
# -----------------------------------

advanced_stat_names = [
    "pace",
    "possessions",

    "usage_percentage",
    "estimated_usage_percentage",

    "offensive_rating",
    "defensive_rating",
    "net_rating",

    "estimated_pace",

    "true_shooting_percentage",
    "effective_field_goal_percentage",

    "assist_percentage",
    "rebound_percentage",

    "pct_fga",
    "pct_fta",
    "pct_points",
    "pct_3pa",
    "pct_3pm",

    "touches",
    "passes",

    "fouls_drawn",

    "points_paint",
    "points_fast_break"
]


advanced_feature_columns = []


for column in all_feature_columns:

    for stat_name in advanced_stat_names:

        if column.endswith(
            "_" + stat_name
        ):

            advanced_feature_columns.append(
                column
            )

            break


basic_feature_columns = [
    column
    for column in all_feature_columns
    if column not in advanced_feature_columns
]


print()
print("FEATURE GROUPS")
print("=" * 70)


print(
    "Basic features:",
    len(basic_feature_columns)
)

print(
    "Advanced features:",
    len(advanced_feature_columns)
)

print(
    "Combined features:",
    len(all_feature_columns)
)


# -----------------------------------
# TARGET
# -----------------------------------

y = data[
    TARGET
].astype(float)


# -----------------------------------
# TIME SPLIT
# -----------------------------------

split_index = int(
    len(data)
    * (1 - TEST_PERCENT)
)


y_train = y.iloc[
    :split_index
].copy()


y_test = y.iloc[
    split_index:
].copy()


print()
print("TIME-BASED SPLIT")
print("=" * 70)


print(
    "Training games:",
    len(y_train)
)

print(
    "Testing games:",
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


# -----------------------------------
# BUILD MODEL
# -----------------------------------

def create_model(
    feature_columns
):

    categorical_features = [
        column
        for column in [
            "player_id",
            "team_id",
            "opponent_team_id",
            "season"
        ]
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


    regressor = (
        GradientBoostingRegressor(
            n_estimators=300,
            learning_rate=0.03,
            max_depth=2,
            loss="huber",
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


# -----------------------------------
# TEST ONE FEATURE SET
# -----------------------------------

def test_feature_set(
    name,
    feature_columns
):

    print()
    print(
        "TRAINING:",
        name
    )

    print(
        "-" * 70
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
            r2
    }


# -----------------------------------
# BASIC MODEL
# -----------------------------------

basic_result = test_feature_set(
    "Basic features only",
    basic_feature_columns
)


# -----------------------------------
# BASIC + ADVANCED MODEL
# -----------------------------------

advanced_result = test_feature_set(
    "Basic + advanced features",
    all_feature_columns
)


# -----------------------------------
# RESULTS
# -----------------------------------

results = pd.DataFrame(
    [
        basic_result,
        advanced_result
    ]
)


results.to_csv(
    OUTPUT_FILE,
    index=False
)


basic_mae = (
    basic_result[
        "mae"
    ]
)


advanced_mae = (
    advanced_result[
        "mae"
    ]
)


advanced_gain = (
    basic_mae
    -
    advanced_mae
)


percent_gain = (
    advanced_gain
    / basic_mae
    * 100
)


print()
print("ABLATION RESULTS")
print("=" * 70)


print()
print(
    "BASIC ONLY"
)

print(
    "MAE:",
    round(
        basic_mae,
        3
    )
)


print()
print(
    "BASIC + ADVANCED"
)

print(
    "MAE:",
    round(
        advanced_mae,
        3
    )
)


print()
print("TRUE ADVANCED-STATS EFFECT")
print("=" * 70)


print(
    "MAE improvement:",
    round(
        advanced_gain,
        3
    ),
    "points"
)


print(
    "Percent MAE improvement:",
    round(
        percent_gain,
        2
    ),
    "%"
)


if advanced_gain > 0.10:

    print()
    print(
        "Advanced stats provide a"
        " meaningful improvement ✅"
    )


elif advanced_gain > 0:

    print()
    print(
        "Advanced stats help,"
        " but the improvement is small ⚠️"
    )


else:

    print()
    print(
        "Advanced stats did NOT"
        " improve this model ❌"
    )


print()
print(
    "Saved results as:",
    OUTPUT_FILE
)


print()
print(
    "ABLATION TEST COMPLETE ✅"
)