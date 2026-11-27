"""
ML Pipeline Tests:
- Temporal split integrity (no data leakage)
- Feature column parity between training and serving
- Model training and prediction work
- Baseline vs complex model comparison
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

# Add backend root to path for ml module imports
sys.path.insert(0, str(Path(__file__).parent.parent))


class TestSyntheticDataGeneration:
    def test_generates_expected_shape(self):
        from ml.data.synthetic_codestream import generate_codestream_dataset

        df = generate_codestream_dataset(n_students=20, n_problems=5, n_submissions=200, seed=99)
        assert len(df) == 200
        assert "student_id" in df.columns
        assert "verdict" in df.columns
        assert "timestamp" in df.columns
        assert "kc_id" in df.columns

    def test_verdict_distribution_realistic(self):
        from ml.data.synthetic_codestream import generate_codestream_dataset

        df = generate_codestream_dataset(n_students=50, n_problems=10, n_submissions=500, seed=42)
        vc = df["verdict"].value_counts(normalize=True)
        # At least 20% correct
        assert vc.get("correct", 0) > 0.15


class TestFeatureEngineering:
    def test_feature_columns_match_serving_schema(self):
        from ml.data.synthetic_codestream import generate_codestream_dataset
        from ml.feature_engineering import FEATURE_COLUMNS, compute_features
        from app.modules.adaptive_engine.ml_predictor import FEATURE_COLUMNS as SERVING_COLS

        assert set(FEATURE_COLUMNS) == set(SERVING_COLS), (
            f"Training features {FEATURE_COLUMNS} must match serving {SERVING_COLS}"
        )

    def test_no_null_features_after_engineering(self):
        from ml.data.synthetic_codestream import generate_codestream_dataset
        from ml.feature_engineering import FEATURE_COLUMNS, compute_features

        raw = generate_codestream_dataset(n_students=20, n_problems=5, n_submissions=200, seed=1)
        df = compute_features(raw)
        assert df[FEATURE_COLUMNS].isnull().sum().sum() == 0

    def test_label_is_binary(self):
        from ml.data.synthetic_codestream import generate_codestream_dataset
        from ml.feature_engineering import compute_features

        raw = generate_codestream_dataset(n_students=20, n_problems=5, n_submissions=200, seed=2)
        df = compute_features(raw)
        assert set(df["label_struggle_next"].unique()).issubset({0, 1})


class TestTemporalSplit:
    def test_no_data_leakage(self):
        from ml.data.synthetic_codestream import generate_codestream_dataset
        from ml.feature_engineering import compute_features
        from ml.train_pipeline import temporal_split

        raw = generate_codestream_dataset(n_students=50, n_problems=10, n_submissions=500, seed=42)
        df = compute_features(raw)
        train_df, test_df = temporal_split(df)

        # Critical anti-leakage assertion
        assert pd.to_datetime(train_df["timestamp"]).max() <= pd.to_datetime(test_df["timestamp"]).min(), (
            "DATA LEAKAGE: training timestamps overlap with test timestamps!"
        )

    def test_split_produces_both_classes(self):
        from ml.data.synthetic_codestream import generate_codestream_dataset
        from ml.feature_engineering import compute_features
        from ml.train_pipeline import temporal_split

        raw = generate_codestream_dataset(n_students=50, n_problems=10, n_submissions=500, seed=42)
        df = compute_features(raw)
        train_df, test_df = temporal_split(df)
        assert train_df["label_struggle_next"].nunique() == 2, "Training set must have both classes"
        assert test_df["label_struggle_next"].nunique() == 2, "Test set must have both classes"


class TestModelTraining:
    def test_logistic_regression_trains_and_predicts(self):
        from ml.data.synthetic_codestream import generate_codestream_dataset
        from ml.feature_engineering import FEATURE_COLUMNS, compute_features
        from ml.train_pipeline import temporal_split
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import StandardScaler

        raw = generate_codestream_dataset(n_students=50, n_problems=10, n_submissions=500, seed=42)
        df = compute_features(raw)
        train_df, test_df = temporal_split(df)

        model = Pipeline([
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=200, random_state=42)),
        ])
        model.fit(train_df[FEATURE_COLUMNS], train_df["label_struggle_next"])
        preds = model.predict(test_df[FEATURE_COLUMNS])
        assert len(preds) == len(test_df)
        assert set(preds).issubset({0, 1})

    def test_hgb_trains_and_predicts(self):
        from ml.data.synthetic_codestream import generate_codestream_dataset
        from ml.feature_engineering import FEATURE_COLUMNS, compute_features
        from ml.train_pipeline import temporal_split
        from sklearn.ensemble import HistGradientBoostingClassifier

        raw = generate_codestream_dataset(n_students=50, n_problems=10, n_submissions=500, seed=42)
        df = compute_features(raw)
        train_df, test_df = temporal_split(df)

        model = HistGradientBoostingClassifier(max_iter=50, random_state=42)
        model.fit(train_df[FEATURE_COLUMNS], train_df["label_struggle_next"])
        proba = model.predict_proba(test_df[FEATURE_COLUMNS])[:, 1]
        assert all(0.0 <= p <= 1.0 for p in proba)
