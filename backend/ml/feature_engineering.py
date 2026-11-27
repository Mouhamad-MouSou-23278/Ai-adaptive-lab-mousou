"""
Feature Engineering for Adaptive Learning Struggle Predictor.

Computes 7 features matching the online inference schema in ml_predictor.py:
  FEATURE_COLUMNS = [
      "attempts_so_far", "recent_error_rate", "consecutive_errors",
      "compile_error_ratio", "hint_ratio", "prereq_mastery_avg", "p_mastery_bkt"
  ]

Label: label_struggle_next = 1 if the NEXT attempt for this student×KC is incorrect/compile_error.

Uses temporal ordering to prevent data leakage.
"""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

FEATURE_COLUMNS = [
    "attempts_so_far",
    "recent_error_rate",
    "consecutive_errors",
    "compile_error_ratio",
    "hint_ratio",
    "prereq_mastery_avg",
    "p_mastery_bkt",
]

# BKT default parameters (matching KC defaults in schemas.py)
BKT_P_L0 = 0.20
BKT_P_T = 0.18
BKT_P_G = 0.15
BKT_P_S = 0.10


def _bkt_step(p_mastery: float, is_correct: bool) -> float:
    """Single BKT Bayes update — pure, no imports from app."""
    if is_correct:
        num = p_mastery * (1.0 - BKT_P_S)
        den = num + (1.0 - p_mastery) * BKT_P_G
    else:
        num = p_mastery * BKT_P_S
        den = num + (1.0 - p_mastery) * (1.0 - BKT_P_G)
    p_evidence = den if den > 0 else p_mastery
    p_posterior = num / p_evidence if p_evidence > 0 else p_mastery
    return float(np.clip(p_posterior + BKT_P_T * (1.0 - p_posterior), 0.01, 0.99))


def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Transform raw submission log (CodeStream-schema) into feature rows.

    Input DataFrame columns (required):
      student_id, kc_id (or problem_id), verdict, compile_error_flag,
      hint_requested, timestamp, attempt_number

    Output: DataFrame with FEATURE_COLUMNS + label_struggle_next + timestamp
    """
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values(["student_id", "kc_id", "timestamp"]).reset_index(drop=True)

    df["is_error"] = (df["verdict"] != "correct").astype(int)

    rows = []
    for (student_id, kc_id), group in df.groupby(["student_id", "kc_id"]):
        group = group.sort_values("timestamp").reset_index(drop=True)
        p_mastery = BKT_P_L0
        consecutive_errors = 0
        rolling_window = 5

        for i, row in group.iterrows():
            is_correct = row["verdict"] == "correct"
            attempts_so_far = i + 1

            # Rolling error rate (last N attempts)
            start = max(0, i - rolling_window)
            window = group.iloc[start:i]
            recent_error_rate = float(window["is_error"].mean()) if len(window) > 0 else 0.5

            # Compile error ratio
            compile_error_ratio = float(group.iloc[:i + 1]["compile_error_flag"].mean()) if attempts_so_far > 0 else 0.0

            # Hint ratio
            hint_ratio = float(group.iloc[:i + 1]["hint_requested"].mean()) if attempts_so_far > 0 else 0.0

            # BKT current mastery (before this attempt)
            features_row = {
                "student_id": student_id,
                "kc_id": kc_id,
                "timestamp": row["timestamp"],
                "attempts_so_far": float(attempts_so_far),
                "recent_error_rate": round(recent_error_rate, 4),
                "consecutive_errors": float(consecutive_errors),
                "compile_error_ratio": round(compile_error_ratio, 4),
                "hint_ratio": round(hint_ratio, 4),
                "prereq_mastery_avg": 1.0,  # No prerequisites in synthetic data
                "p_mastery_bkt": round(p_mastery, 4),
            }

            # Label: does the NEXT attempt fail? (1 = struggle)
            if i + 1 < len(group):
                next_verdict = group.iloc[i + 1]["verdict"]
                features_row["label_struggle_next"] = 0 if next_verdict == "correct" else 1
            else:
                features_row["label_struggle_next"] = None  # Last attempt — no label

            rows.append(features_row)

            # Update BKT and consecutive error counter
            p_mastery = _bkt_step(p_mastery, is_correct)
            consecutive_errors = 0 if is_correct else consecutive_errors + 1

    result = pd.DataFrame(rows)
    result = result.dropna(subset=["label_struggle_next"]).reset_index(drop=True)
    result["label_struggle_next"] = result["label_struggle_next"].astype(int)
    logger.info(
        "Feature engineering complete: %d rows, positive_rate=%.3f",
        len(result),
        float(result["label_struggle_next"].mean()),
    )
    return result


if __name__ == "__main__":
    from pathlib import Path
    from ml.data.synthetic_codestream import generate_codestream_dataset

    df_raw = generate_codestream_dataset()
    df_feat = compute_features(df_raw)
    out = Path(__file__).parent / "features.parquet"
    df_feat.to_parquet(out, index=False)
    print(f"Features saved: {len(df_feat)} rows")
    print(df_feat[FEATURE_COLUMNS + ["label_struggle_next"]].describe())
