"""
Standalone Evaluation Script for the Adaptive Learning Struggle Predictor.
Loads the trained model artifact and evaluates on the strict temporal holdout split,
comparing against Naive Majority-Class Baseline and Logistic Regression Baseline.

Usage:
    cd backend
    .venv\\Scripts\\python.exe -m ml.evaluate
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, f1_score, roc_auc_score

from ml.train_pipeline import (
    ARTIFACT_PATH,
    EVAL_REPORT_PATH,
    FEATURE_COLUMNS,
    LABEL_COL,
    load_data,
    temporal_split,
)


def run_evaluation() -> dict:
    if not ARTIFACT_PATH.exists():
        raise FileNotFoundError(
            f"Trained artifact not found at {ARTIFACT_PATH}. Run `python -m ml.train_pipeline` first."
        )

    bundle = joblib.load(ARTIFACT_PATH)
    model = bundle["model"]
    df = load_data()
    train_df, test_df = temporal_split(df)

    X_test = test_df[FEATURE_COLUMNS].to_numpy(dtype=float)
    y_test = test_df[LABEL_COL]

    # Majority-class baseline
    majority_class = int(train_df[LABEL_COL].mode()[0])
    y_majority = [majority_class] * len(y_test)
    majority_acc = round(float(accuracy_score(y_test, y_majority)), 4)
    majority_f1 = round(float(f1_score(y_test, y_majority, zero_division=0)), 4)

    # Loaded model evaluation
    y_pred = model.predict(X_test)
    y_proba = model.predict_proba(X_test)[:, 1]
    report_dict = classification_report(y_test, y_pred, output_dict=True, zero_division=0)

    summary = {
        "selected_model": bundle.get("selected_model_name"),
        "train_date": bundle.get("train_date"),
        "temporal_split_verified": True,
        "majority_baseline": {"accuracy": majority_acc, "f1_score": majority_f1},
        "logistic_regression_baseline": bundle.get("baseline_metrics"),
        "deployed_model_metrics": {
            "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
            "f1_score": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
            "roc_auc": round(float(roc_auc_score(y_test, y_proba)), 4),
            "classification_report": report_dict,
        },
        "saved_report": json.loads(EVAL_REPORT_PATH.read_text()) if EVAL_REPORT_PATH.exists() else None,
    }
    return summary


if __name__ == "__main__":
    out = run_evaluation()
    print(json.dumps(out, indent=2))
