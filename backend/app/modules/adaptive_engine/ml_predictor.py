"""
Online ML Inference Adapter (Training-Serving Separation).
Loads offline-trained scikit-learn artifact (`ml/artifacts/adaptive_model.joblib`)
behind the `ENABLE_ML_RECOMMENDATIONS` feature flag and predicts struggle risk
using the exact same 7 features computed during offline CodeStream training.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional

import joblib

from app.core.config import settings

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


class StruggleRiskPredictor:
    """Lazy loader for the offline-trained scikit-learn struggle predictor."""

    def __init__(self) -> None:
        self._bundle: Optional[Dict[str, Any]] = None
        self._load_attempted = False

    def _ensure_loaded(self) -> Optional[Dict[str, Any]]:
        if not settings.ENABLE_ML_RECOMMENDATIONS:
            return None
        if self._load_attempted:
            return self._bundle
        self._load_attempted = True
        artifact = Path(settings.ML_MODEL_PATH)
        if not artifact.is_absolute():
            artifact = (Path(__file__).resolve().parents[3] / artifact).resolve()
        if artifact.exists():
            try:
                self._bundle = joblib.load(artifact)
                logger.info(
                    "Loaded ML model artifact '%s' (model=%s)",
                    artifact.name,
                    self._bundle.get("selected_model_name"),
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed to load ML artifact '%s': %s", artifact, exc)
                self._bundle = None
        return self._bundle

    def reload(self) -> None:
        self._load_attempted = False
        self._bundle = None
        self._ensure_loaded()

    def predict_struggle_risk(self, features: Dict[str, float]) -> Optional[float]:
        """Return P(struggle on next attempt) in [0, 1], or None when disabled/unavailable."""
        bundle = self._ensure_loaded()
        if bundle is None or "model" not in bundle:
            return None
        try:
            row = [[float(features.get(col, 0.0)) for col in FEATURE_COLUMNS]]
            proba = bundle["model"].predict_proba(row)[0][1]
            return round(float(proba), 4)
        except Exception as exc:  # noqa: BLE001
            logger.warning("ML inference failed; falling back to BKT/rules: %s", exc)
            return None


ml_predictor = StruggleRiskPredictor()
