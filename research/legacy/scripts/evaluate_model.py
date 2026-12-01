import os
import joblib
import pandas as pd

from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    brier_score_loss,
    log_loss,
    roc_auc_score
)


# -----------------------------------
# SETTINGS
# -----------------------------------

DATA_FILE = "training_dataset.csv"

MODEL_FILE = (
    "models/"
    "points_25_plus_model.joblib"
)

TEST_PERCENT = 0.20

OUTPUT_FILE = (
    "evaluation_predictions.csv"
)


# -----------------------------------
# CHECK FILES
# -----------------------------------

if not os.path.exists(DATA_FILE):

    raise FileNotFoundError(
        f"{DATA_FILE} was not found."
    )


if not os.path.exists(MODEL_FILE):

    raise FileNotFoundError(
        f"{MODEL_FILE} was not found."
    )


# -----------------------------------
# LOAD DATA
# -----------------------------------

print()
print(
    "LOADING DATA + MODEL"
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


data = (
    data
    .sort_values("game_date")
    .reset_index(drop=True)
)


saved_model = joblib.load(
    MODEL_FILE
)


model = saved_model[
    "model"
]


feature_columns = saved_model[
    "feature_columns"
]


target_name = saved_model[
    "target"
]


print(
    "Rows:",
    len(data)
)

print(
    "Target:",
    target_name
)


# -----------------------------------
# SAME TIME SPLIT AS TRAINING
# -----------------------------------

split_index = int(
    len(data)
    * (1 - TEST_PERCENT)
)


test_data = (
    data
    .iloc[split_index:]
    .copy()
)


X_test = (
    test_data[
        feature_columns
    ]
    .copy()
)


y_test = (
    test_data[
        target_name
    ]
    .astype(int)
)


# -----------------------------------
# MODEL PREDICTIONS
# -----------------------------------

probabilities = (
    model
    .predict_proba(X_test)[:, 1]
)


predictions = (
    probabilities >= 0.50
).astype(int)


# -----------------------------------
# MAIN METRICS
# -----------------------------------

accuracy = accuracy_score(
    y_test,
    predictions
)


balanced_accuracy = (
    balanced_accuracy_score(
        y_test,
        predictions
    )
)


precision = precision_score(
    y_test,
    predictions,
    zero_division=0
)


recall = recall_score(
    y_test,
    predictions,
    zero_division=0
)


f1 = f1_score(
    y_test,
    predictions,
    zero_division=0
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


tn, fp, fn, tp = (
    confusion_matrix(
        y_test,
        predictions
    )
    .ravel()
)


specificity = (
    tn / (tn + fp)
    if (tn + fp) > 0
    else 0
)


# -----------------------------------
# MAIN REPORT
# -----------------------------------

print()
print(
    "MODEL EVALUATION"
)

print(
    "=" * 60
)


print(
    "Test games:",
    len(y_test)
)


print()
print(
    "Accuracy:",
    round(
        accuracy * 100,
        2
    ),
    "%"
)


print(
    "Balanced accuracy:",
    round(
        balanced_accuracy * 100,
        2
    ),
    "%"
)


print(
    "Precision:",
    round(
        precision * 100,
        2
    ),
    "%"
)


print(
    "Recall:",
    round(
        recall * 100,
        2
    ),
    "%"
)


print(
    "Specificity:",
    round(
        specificity * 100,
        2
    ),
    "%"
)


print(
    "F1 score:",
    round(
        f1,
        4
    )
)


print()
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


# -----------------------------------
# CONFUSION MATRIX
# -----------------------------------

print()
print(
    "CONFUSION MATRIX"
)

print(
    "=" * 60
)


print(
    "True negatives:",
    tn
)

print(
    "False positives:",
    fp
)

print(
    "False negatives:",
    fn
)

print(
    "True positives:",
    tp
)


# -----------------------------------
# CREATE RESULTS TABLE
# -----------------------------------

results = pd.DataFrame(
    {
        "game_date":
            test_data[
                "game_date"
            ].values,

        "player_id":
            test_data[
                "player_id"
            ].values,

        "opponent_team_id":
            test_data[
                "opponent_team_id"
            ].values,

        "actual":
            y_test.values,

        "probability":
            probabilities,

        "prediction":
            predictions
    }
)


# -----------------------------------
# YES CONFIDENCE ANALYSIS
# -----------------------------------

print()
print(
    "HIGH-CONFIDENCE YES PREDICTIONS"
)

print(
    "=" * 60
)


yes_thresholds = [
    0.50,
    0.60,
    0.70,
    0.80,
    0.90
]


for threshold in yes_thresholds:

    subset = results[
        results["probability"]
        >= threshold
    ]


    if len(subset) == 0:

        print(
            f"{int(threshold * 100)}%+:",
            "No predictions"
        )

        continue


    actual_rate = (
        subset["actual"].mean()
    )


    print(
        f"{int(threshold * 100)}%+ |",
        "Predictions:",
        len(subset),
        "| Actual 25+ rate:",
        round(
            actual_rate * 100,
            2
        ),
        "%"
    )


# -----------------------------------
# HIGH-CONFIDENCE NO ANALYSIS
# -----------------------------------

print()
print(
    "HIGH-CONFIDENCE NO PREDICTIONS"
)

print(
    "=" * 60
)


no_thresholds = [
    0.40,
    0.30,
    0.20,
    0.10
]


for threshold in no_thresholds:

    subset = results[
        results["probability"]
        <= threshold
    ]


    if len(subset) == 0:

        print(
            f"{int(threshold * 100)}%-:",
            "No predictions"
        )

        continue


    no_accuracy = (
        1
        -
        subset["actual"].mean()
    )


    print(
        f"{int(threshold * 100)}%- |",
        "Predictions:",
        len(subset),
        "| Actual UNDER-25 rate:",
        round(
            no_accuracy * 100,
            2
        ),
        "%"
    )


# -----------------------------------
# CALIBRATION BUCKETS
# -----------------------------------

results[
    "probability_bucket"
] = pd.cut(
    results[
        "probability"
    ],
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
        number_of_games=(
            "actual",
            "size"
        ),

        predicted_probability=(
            "probability",
            "mean"
        ),

        actual_25_plus_rate=(
            "actual",
            "mean"
        )
    )
)


calibration[
    "predicted_probability"
] *= 100


calibration[
    "actual_25_plus_rate"
] *= 100


print()
print(
    "CALIBRATION"
)

print(
    "=" * 60
)


print(
    calibration.round(2)
)


# -----------------------------------
# CALIBRATION ERROR
# -----------------------------------

calibration_nonempty = (
    calibration[
        calibration[
            "number_of_games"
        ] > 0
    ]
)


weighted_error = (
    (
        abs(
            calibration_nonempty[
                "predicted_probability"
            ]
            -
            calibration_nonempty[
                "actual_25_plus_rate"
            ]
        )
        *
        calibration_nonempty[
            "number_of_games"
        ]
    ).sum()
    /
    calibration_nonempty[
        "number_of_games"
    ].sum()
)


print()
print(
    "Average calibration error:",
    round(
        weighted_error,
        2
    ),
    "percentage points"
)


# -----------------------------------
# SAVE PREDICTIONS
# -----------------------------------

results.to_csv(
    OUTPUT_FILE,
    index=False
)


print()
print(
    "EVALUATION COMPLETE ✅"
)

print(
    "=" * 60
)


print(
    "Saved individual predictions as:"
)

print(
    OUTPUT_FILE
)


print()
print(
    "NEXT QUESTION:"
)

print(
    "Can the model's probabilities"
)

print(
    "beat actual market prices?"
)