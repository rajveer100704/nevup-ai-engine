"""
Hybrid Decision Engine.

Fuses rule-based detection (70%) with ML classification (30%).
Returns final pathology, confidence, evidence, and full reasoning chain.
"""

from core.features import extract_features
from core.rules import detect_primary, detect_all
from core import model as ml_model


def decide(trades: list) -> dict:
    """
    Run the full decision pipeline on a list of trades.
    
    Pipeline:
    1. Extract behavioral features
    2. Run rule engine (primary)
    3. Run ML model (secondary)
    4. Fuse with weighted confidence
    5. Return decision with reasoning chain
    
    Returns:
        dict with: label, confidence, evidenceSessions, evidenceTrades,
                   features, reasoning
    """
    # Guard: empty trades
    if not trades:
        return {
            "label": "none",
            "confidence": 0.0,
            "evidenceSessions": [],
            "evidenceTrades": [],
            "features": {"n_trades": 0},
            "reasoning": {"rule_triggered": "no_trades_provided"},
        }

    # Step 1: Feature extraction
    features = extract_features(trades)

    # Step 2: Rule engine
    rule_label, rule_conf, rule_sessions, rule_trades, rule_reasoning = detect_primary(
        features, trades
    )

    # Step 3: ML model
    ml_label, ml_conf = ("unknown", 0.0)
    if ml_model.is_trained():
        ml_label, ml_conf = ml_model.predict(features)

    # Step 4: Hybrid fusion
    if rule_conf >= 0.7:
        # Rules are confident — they dominate
        final_label = rule_label
        final_conf = 0.7 * rule_conf + 0.3 * (ml_conf if ml_label == rule_label else ml_conf * 0.3)
    elif ml_model.is_trained() and ml_conf > rule_conf:
        # ML is more confident
        final_label = ml_label
        final_conf = 0.3 * ml_conf + 0.7 * (rule_conf if rule_label == ml_label else rule_conf * 0.3)
    else:
        final_label = rule_label
        final_conf = rule_conf

    final_conf = min(round(final_conf, 4), 1.0)

    # Step 5: Build reasoning chain
    reasoning = {
        "rule_triggered": rule_reasoning.get("rule_triggered", "none"),
        "rule_confidence": rule_conf,
        "ml_prediction": ml_label,
        "ml_confidence": round(ml_conf, 4),
        "fusion_method": "rule_dominant" if rule_conf >= 0.7 else "ml_assist",
        "features_used": rule_reasoning.get("features_used", {}),
        "all_rule_scores": rule_reasoning.get("all_scores", {}),
    }

    return {
        "label": final_label,
        "confidence": final_conf,
        "evidenceSessions": rule_sessions,
        "evidenceTrades": rule_trades,
        "features": features,
        "reasoning": reasoning,
    }


def decide_for_user(all_trades_by_session: dict) -> dict:
    """
    Decide pathology for a full user (all sessions combined).
    
    Args:
        all_trades_by_session: dict of {sessionId: [trades]}
    
    Returns:
        Same as decide() but across all sessions.
    """
    all_trades = []
    for session_trades in all_trades_by_session.values():
        all_trades.extend(session_trades)

    return decide(all_trades)
