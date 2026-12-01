import joblib
import pandas as pd


MODEL_FILE = "models/best_points_model_v3.joblib"
DATA_FILE = "training_dataset_v3.csv"


print()
print("LOADING FINAL PREGAME MODEL")
print("=" * 60)


model = joblib.load(
    MODEL_FILE
)


data = pd.read_csv(
    DATA_FILE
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


# Take one historical game just to prove
# the saved model loads and predicts correctly.
example = data.iloc[[-1]].copy()


X_example = example[
    feature_columns
]


actual_points = float(
    example[
        "target_points"
    ].iloc[0]
)


prediction = float(
    model.predict(
        X_example
    )[0]
)


print()
print("TEST PREDICTION")
print("=" * 60)


print(
    "Player ID:",
    example[
        "player_id"
    ].iloc[0]
)


print(
    "Game date:",
    example[
        "game_date"
    ].iloc[0].date()
)


print(
    "Opponent team ID:",
    example[
        "opponent_team_id"
    ].iloc[0]
)


print()
print(
    "Predicted points:",
    round(
        prediction,
        2
    )
)


print(
    "Actual points:",
    round(
        actual_points,
        2
    )
)


print(
    "Absolute error:",
    round(
        abs(
            prediction
            -
            actual_points
        ),
        2
    )
)


print()
print(
    "PREGAME MODEL LOAD TEST COMPLETE ✅"
)