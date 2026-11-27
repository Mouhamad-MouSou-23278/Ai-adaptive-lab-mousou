"""
Offline ML Training Pipeline — Adaptive Struggle Predictor.

Training-Serving Separation:
- Offline: this script trains on synthetic CodeStream + live platform data
- Serving: app/modules/adaptive_engine/ml_predictor.py loads the joblib artifact

Design:
- Temporal split: max(train.timestamp) <= min(test.timestamp) — no data leakage
- Baseline: LogisticRegression with standard scaler
- Complex: HistGradientBoostingClassifier (handles imbalanced data, missing values)
- Evaluation: ROC-AUC, F1, accuracy + no-leakage assertion
- Artifact: saved to ml/artifacts/adaptive_model.joblib

Usage:
    cd backend
    .venv\\Scripts\\python.exe -m ml.train_pipeline
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("ml.train_pipeline")

FEATURE_COLUMNS = [
    "attempts_so_far",
    "recent_error_rate",
    "consecutive_errors",
    "compile_error_ratio",
    "hint_ratio",
    "prereq_mastery_avg",
    "p_mastery_bkt",
]
LABEL_COL = "label_struggle_next"
TEMPORAL_COL = "timestamp"
TRAIN_FRACTION = 0.80
ARTIFACT_DIR = Path(__file__).parent / "artifacts"
ARTIFACT_PATH = ARTIFACT_DIR / "adaptive_model.joblib"
EVAL_REPORT_PATH = ARTIFACT_DIR / "eval_report.json"


def load_data() -> pd.DataFrame:
    """Load synthetic CodeStream data and optionally merge live platform snapshots."""
    # Synthetic CodeStream-schema data
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from ml.data.synthetic_codestream import generate_codestream_dataset
    from ml.feature_engineering import compute_features

    logger.info("Generating synthetic CodeStream training data...")
    raw = generate_codestream_dataset(seed=42)
    df = compute_features(raw)
    logger.info("Synthetic features: %d rows", len(df))

    # Attempt to load live platform data from ml_feature_snapshots (optional)
    try:
        import asyncio
        import os
        # Only attempt if DATABASE_URL is set
        db_url = os.environ.get("DATABASE_URL", "")
        if db_url and "labdb" in db_url:
            asyncio.run(_load_platform_snapshots(df))
    except Exception as exc:
        logger.info("Platform snapshot loading skipped: %s", exc)

    return df


async def _load_platform_snapshots(df: pd.DataFrame) -> pd.DataFrame:
    """Load live feature snapshots from the platform database (optional merge)."""
    try:
        import asyncpg
        import os
        conn = await asyncpg.connect(os.environ["DATABASE_URL"])
        rows = await conn.fetch(
            """
            SELECT student_id::text as student_id, kc_id::text as kc_id,
                   recorded_at as timestamp,
                   attempts_so_far, recent_error_rate, consecutive_errors,
                   compile_error_ratio, hint_ratio, prereq_mastery_avg, p_mastery_bkt,
                   label_struggle_next
            FROM ml_feature_snapshots
            WHERE label_struggle_next IS NOT NULL
            """
        )
        await conn.close()
        if rows:
            platform_df = pd.DataFrame([dict(r) for r in rows])
            logger.info("Loaded %d platform feature snapshots", len(platform_df))
            return pd.concat([df, platform_df], ignore_index=True)
    except Exception as exc:
        logger.warning("Could not load platform snapshots: %s", exc)
    return df


def temporal_split(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Split on time ordering — training data must be chronologically before test data.
    Asserts no data leakage: max(train.timestamp) <= min(test.timestamp).
    """
    df = df.sort_values(TEMPORAL_COL).reset_index(drop=True)
    split_idx = int(len(df) * TRAIN_FRACTION)
    train_df = df.iloc[:split_idx].copy()
    test_df = df.iloc[split_idx:].copy()

    # Anti-leakage assertion (critical invariant)
    assert pd.to_datetime(train_df[TEMPORAL_COL]).max() <= pd.to_datetime(test_df[TEMPORAL_COL]).min(), (
        f"LEAKAGE DETECTED: train.max_ts={train_df[TEMPORAL_COL].max()} "
        f"> test.min_ts={test_df[TEMPORAL_COL].min()}"
    )
    logger.info(
        "Temporal split: train=%d (up to %s), test=%d (from %s)",
        len(train_df),
        train_df[TEMPORAL_COL].max(),
        len(test_df),
        test_df[TEMPORAL_COL].min(),
    )
    return train_df, test_df


def evaluate_model(model: Any, X_test: pd.DataFrame, y_test: pd.Series, name: str) -> Dict[str, Any]:
    """Compute classification metrics."""
    y_pred = model.predict(X_test)
    try:
        y_proba = model.predict_proba(X_test)[:, 1]
        auc = round(float(roc_auc_score(y_test, y_proba)), 4)
    except Exception:
        auc = None

    metrics = {
        "model_name": name,
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "f1_score": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "roc_auc": auc,
        "test_size": len(y_test),
        "positive_rate": round(float(y_test.mean()), 4),
    }
    logger.info(
        "%s → accuracy=%.4f | f1=%.4f | roc_auc=%s",
        name, metrics["accuracy"], metrics["f1_score"], metrics["roc_auc"]
    )
    return metrics


def train() -> Dict[str, Any]:
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

    df = load_data()
    train_df, test_df = temporal_split(df)

    X_train = train_df[FEATURE_COLUMNS].to_numpy(dtype=float)
    y_train = train_df[LABEL_COL]
    X_test = test_df[FEATURE_COLUMNS].to_numpy(dtype=float)
    y_test = test_df[LABEL_COL]

    logger.info(
        "Class balance — train: %.2f%% positive, test: %.2f%% positive",
        y_train.mean() * 100, y_test.mean() * 100
    )

    # ── Baseline: Logistic Regression ────────────────────────────
    baseline = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(max_iter=500, C=1.0, random_state=42, class_weight="balanced")),
    ])
    baseline.fit(X_train, y_train)
    baseline_metrics = evaluate_model(baseline, X_test, y_test, "LogisticRegression-baseline")

    # ── Complex: Histogram Gradient Boosting ─────────────────────
    hgb = HistGradientBoostingClassifier(
        max_iter=200,
        learning_rate=0.05,
        max_depth=4,
        min_samples_leaf=20,
        random_state=42,
        class_weight="balanced",
    )
    hgb.fit(X_train, y_train)
    hgb_metrics = evaluate_model(hgb, X_test, y_test, "HistGradientBoosting")

    # ── Select best model by F1 ───────────────────────────────────
    if hgb_metrics["f1_score"] >= baseline_metrics["f1_score"]:
        best_model = hgb
        best_name = "HistGradientBoosting"
        best_metrics = hgb_metrics
    else:
        best_model = baseline
        best_name = "LogisticRegression-baseline"
        best_metrics = baseline_metrics

    logger.info("Selected model: %s (f1=%.4f)", best_name, best_metrics["f1_score"])

    # ── Save artifact ─────────────────────────────────────────────
    bundle = {
        "model": best_model,
        "selected_model_name": best_name,
        "feature_columns": FEATURE_COLUMNS,
        "train_date": datetime.now(timezone.utc).isoformat(),
        "train_size": len(train_df),
        "test_size": len(test_df),
        "metrics": best_metrics,
        "baseline_metrics": baseline_metrics,
        "temporal_split_max_train_ts": str(train_df[TEMPORAL_COL].max()),
        "temporal_split_min_test_ts": str(test_df[TEMPORAL_COL].min()),
    }
    joblib.dump(bundle, ARTIFACT_PATH, compress=3)
    logger.info("Artifact saved to %s", ARTIFACT_PATH)

    # ── Save eval report ─────────────────────────────────────────
    report = {
        "baseline": baseline_metrics,
        "complex": hgb_metrics,
        "selected": best_name,
        "feature_columns": FEATURE_COLUMNS,
        "data_rows": len(df),
        "train_rows": len(train_df),
        "test_rows": len(test_df),
        "leakage_check": "passed",
    }
    with open(EVAL_REPORT_PATH, "w") as f:
        json.dump(report, f, indent=2)
    logger.info("Eval report saved to %s", EVAL_REPORT_PATH)

    return report


if __name__ == "__main__":
    report = train()
    print("\n=== Training Complete ===")
    print(json.dumps(report, indent=2))
