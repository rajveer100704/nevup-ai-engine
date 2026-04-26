"""
ML Classifier (secondary signal, 30% weight in hybrid fusion).

Uses RandomForestClassifier for generalization beyond hard-coded rules.
Trained on seed dataset features → pathology labels.

random_state=42 for deterministic reproducibility.
"""

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import LabelEncoder

# Global model state
_clf = None
_label_encoder = None
_feature_keys = None
_is_trained = False


# Features used for ML model (subset of full features, numeric only)
ML_FEATURE_KEYS = [
    "n_trades", "n_sessions", "win_rate", "avg_pnl", "pnl_std",
    "revenge_count", "revenge_ratio",
    "avg_trades_per_session", "max_trades_per_session", "max_trades_30min", "avg_gap_seconds",
    "greedy_ratio", "fomo_entry_ratio",
    "plan_avg", "plan_low_ratio",
    "avg_win_pnl_ratio", "avg_win_duration",
    "avg_loss_pnl_ratio", "avg_loss_duration", "loss_win_duration_ratio",
    "avg_tilt_score", "loss_follow_ratio",
    "time_bias_spread", "am_pm_diff",
    "qty_cv", "pos_value_cv",
    "calm_ratio", "anxious_ratio", "fearful_ratio", "neutral_ratio",
]


def _features_to_vector(features: dict) -> np.ndarray:
    """Convert feature dict to numpy array for ML model."""
    return np.array([features.get(k, 0) for k in ML_FEATURE_KEYS], dtype=float)


def train(feature_list: list, labels: list):
    """
    Train the ML model on seed dataset.
    
    Args:
        feature_list: list of feature dicts (one per trader)
        labels: list of pathology labels (strings)
    """
    global _clf, _label_encoder, _feature_keys, _is_trained

    _label_encoder = LabelEncoder()
    y = _label_encoder.fit_transform(labels)

    X = np.array([_features_to_vector(f) for f in feature_list])

    # Replace NaN/Inf with 0
    X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)

    _clf = RandomForestClassifier(
        n_estimators=100,
        random_state=42,
        max_depth=5,
        min_samples_split=2,
    )
    _clf.fit(X, y)
    _feature_keys = ML_FEATURE_KEYS
    _is_trained = True


def predict(features: dict) -> tuple:
    """
    Predict pathology from features.
    
    Returns:
        (label: str, confidence: float)
    """
    global _clf, _label_encoder, _is_trained

    if not _is_trained:
        return ("unknown", 0.0)

    x = _features_to_vector(features).reshape(1, -1)
    x = np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)

    proba = _clf.predict_proba(x)[0]
    pred_idx = np.argmax(proba)
    confidence = float(proba[pred_idx])
    label = _label_encoder.inverse_transform([pred_idx])[0]

    return (label, confidence)


def is_trained() -> bool:
    """Check if the model has been trained."""
    return _is_trained
