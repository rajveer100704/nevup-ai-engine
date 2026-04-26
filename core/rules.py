"""
Rule-Based Pathology Detection Engine.

9 deterministic detectors, each returns:
- pathology label
- confidence score (0-1)
- evidence: sessionIds + tradeIds that support the claim

Thresholds calibrated against NevUp seed dataset (10 traders, 388 trades).
Uses a SCORING approach: all 9 rules run, highest score wins.
"""

from datetime import datetime


def detect_all(features: dict, trades: list) -> list:
    """
    Run all 9 pathology detectors.
    Returns list of (pathology, confidence, evidence_sessions, evidence_trades) tuples,
    sorted by confidence descending.
    """
    results = []

    results.append(_detect_revenge_trading(features, trades))
    results.append(_detect_overtrading(features, trades))
    results.append(_detect_fomo_entries(features, trades))
    results.append(_detect_plan_non_adherence(features, trades))
    results.append(_detect_premature_exit(features, trades))
    results.append(_detect_loss_running(features, trades))
    results.append(_detect_session_tilt(features, trades))
    results.append(_detect_time_of_day_bias(features, trades))
    results.append(_detect_position_sizing_inconsistency(features, trades))

    # Filter out None results and sort by confidence
    results = [r for r in results if r is not None]
    results.sort(key=lambda x: x[1], reverse=True)

    return results


def detect_primary(features: dict, trades: list) -> tuple:
    """
    Detect the PRIMARY (dominant) pathology for a trader.
    Returns (pathology, confidence, evidence_sessions, evidence_trades, reasoning).
    
    Uses health-check override: if trader shows strong health signals,
    return "none" regardless of low-level rule triggers.
    """
    # Health check — detect "none" (clean trader)
    health_score = _compute_health_score(features)
    if health_score >= 0.75:
        return ("none", 0.95, [], [], {
            "rule_triggered": "health_check_pass",
            "health_score": health_score,
            "all_scores": {},
            "features_used": {
                "win_rate": features.get("win_rate"),
                "plan_avg": features.get("plan_avg"),
                "calm_ratio": features.get("calm_ratio"),
                "revenge_count": features.get("revenge_count"),
            },
        })

    all_results = detect_all(features, trades)

    if not all_results or all_results[0][1] < 0.3:
        return ("none", 0.95, [], [], {"rule": "no_pathology_detected"})

    # Apply cross-rule disambiguation
    all_results = _disambiguate(all_results, features)

    top = all_results[0]
    reasoning = {
        "rule_triggered": f"{top[0]}_detector_v1",
        "all_scores": {r[0]: round(r[1], 4) for r in all_results[:5]},
        "features_used": _get_relevant_features(top[0], features),
    }

    return (top[0], top[1], top[2], top[3], reasoning)


def _compute_health_score(features: dict) -> float:
    """
    Compute a "health score" for the trader.
    High score = no pathology (clean trader).
    
    Healthy trader profile:
    - Good win rate (>= 0.55)
    - High plan adherence (>= 3.5)
    - Calm/neutral emotional dominance (>= 0.5)
    - No revenge flags
    - No greedy/anxious/fearful dominance
    """
    score = 0.0
    max_possible = 0.0

    # Win rate
    max_possible += 0.2
    wr = features.get("win_rate", 0)
    if wr >= 0.6:
        score += 0.2
    elif wr >= 0.5:
        score += 0.1

    # Plan adherence
    max_possible += 0.25
    pa = features.get("plan_avg", 3)
    if pa >= 4.0:
        score += 0.25
    elif pa >= 3.5:
        score += 0.15
    elif pa >= 3.0:
        score += 0.05

    # Calm/neutral dominance
    max_possible += 0.25
    calm = features.get("calm_ratio", 0) + features.get("neutral_ratio", 0)
    if calm >= 0.7:
        score += 0.25
    elif calm >= 0.5:
        score += 0.15

    # No revenge trading
    max_possible += 0.15
    rc = features.get("revenge_count", 0)
    if rc == 0:
        score += 0.15

    # No extreme emotional states
    max_possible += 0.15
    greedy = features.get("greedy_ratio", 0)
    anxious = features.get("anxious_ratio", 0)
    fearful = features.get("fearful_ratio", 0)
    if greedy < 0.1 and anxious < 0.1 and fearful < 0.1:
        score += 0.15

    return score


def _disambiguate(results: list, features: dict) -> list:
    """
    Cross-rule disambiguation for edge cases.
    Handles scenarios where multiple rules fire at similar confidence.
    """
    if len(results) < 2:
        return results

    scores = {r[0]: r[1] for r in results}

    # Rule 1: FOMO vs Plan Non-Adherence
    # If greedy_ratio > 0.5 (DOMINANT emotion), fomo wins over plan_non_adherence
    if "fomo_entries" in scores and "plan_non_adherence" in scores:
        greedy = features.get("greedy_ratio", 0)
        if greedy >= 0.5:
            # Boost fomo, penalize plan
            for i, (p, c, es, et) in enumerate(results):
                if p == "fomo_entries":
                    results[i] = (p, min(c + 0.15, 1.0), es, et)
                if p == "plan_non_adherence":
                    results[i] = (p, max(c - 0.2, 0.0), es, et)

    # Rule 2: Premature Exit - fearful with 100% win rate
    # Morgan Bell pattern: ALL wins but exits too early due to fear
    if "premature_exit" in scores:
        wr = features.get("win_rate", 0)
        fearful = features.get("fearful_ratio", 0)
        if wr >= 0.95 and fearful >= 0.5:
            for i, (p, c, es, et) in enumerate(results):
                if p == "premature_exit":
                    results[i] = (p, 0.95, es, et)

    # Rule 3: Position Sizing - needs to be dominant and NOT explained by emotions
    # If greedy/fearful is high, position sizing is secondary to emotional pathology
    if "position_sizing_inconsistency" in scores:
        greedy = features.get("greedy_ratio", 0)
        fearful = features.get("fearful_ratio", 0)
        calm = features.get("calm_ratio", 0) + features.get("neutral_ratio", 0)
        # If calm is dominant, position sizing is the real issue
        # If emotional, something else is the root cause
        if greedy >= 0.3 or fearful >= 0.3:
            for i, (p, c, es, et) in enumerate(results):
                if p == "position_sizing_inconsistency":
                    results[i] = (p, max(c - 0.15, 0.0), es, et)

    # Re-sort after disambiguation
    results.sort(key=lambda x: x[1], reverse=True)
    return results


# ─── Individual Detectors ───────────────────────────────────────────────────


def _detect_revenge_trading(features: dict, trades: list) -> tuple:
    """
    Revenge trading: trades opened within 90s of a losing close
    in an anxious/fearful state.
    """
    revenge_count = features.get("revenge_count", 0)
    revenge_ratio = features.get("revenge_ratio", 0)
    revenge_manual = features.get("revenge_manual_count", 0)

    score = 0.0
    if revenge_count >= 6:
        score = 0.95
    elif revenge_count >= 4:
        score = 0.85
    elif revenge_count >= 2:
        score = 0.70
    elif revenge_count >= 1:
        score = 0.50

    # Boost for high ratio
    if revenge_ratio > 0.3:
        score = min(score + 0.1, 1.0)

    # Boost for manual detection
    if revenge_manual >= 3:
        score = min(score + 0.05, 1.0)

    evidence_trades = [t["tradeId"] for t in trades if t.get("revengeFlag")]
    evidence_sessions = list(set(t["sessionId"] for t in trades if t.get("revengeFlag")))

    return ("revenge_trading", score, evidence_sessions, evidence_trades)


def _detect_overtrading(features: dict, trades: list) -> tuple:
    """
    Overtrading: excessive trade frequency.
    """
    avg_per_session = features.get("avg_trades_per_session", 0)
    max_per_session = features.get("max_trades_per_session", 0)
    max_30min = features.get("max_trades_30min", 0)
    avg_gap = features.get("avg_gap_seconds", 99999)

    score = 0.0
    if avg_per_session >= 14:
        score = 0.95
    elif avg_per_session >= 10:
        score = 0.85
    elif avg_per_session >= 8:
        score = 0.70
    elif max_30min >= 8:
        score = 0.65

    if avg_gap < 120:
        score = min(score + 0.1, 1.0)

    if max_30min >= 10:
        score = min(score + 0.05, 1.0)

    from collections import Counter
    session_counts = Counter(t.get("sessionId") for t in trades)
    high_sessions = [sid for sid, cnt in session_counts.items() if cnt >= 8]
    evidence_trades = [t["tradeId"] for t in trades[:20]]

    return ("overtrading", score, high_sessions, evidence_trades)


def _detect_fomo_entries(features: dict, trades: list) -> tuple:
    """
    FOMO entries: greedy emotional state + chasing momentum.
    
    Calibrated against:
    - Sam Rivera (TRUE positive): greedy=0.83, calm=0.17 → greedy DOMINANT
    - Casey Kim (FALSE positive risk): greedy=0.49, calm=0.20 → borderline
    - Quinn Torres (FALSE positive risk): greedy=0.43, calm=0.57 → calm DOMINANT
    
    KEY RULE: greedy must be the DOMINANT emotion (greedy > calm) to score high.
    If calm > greedy, this is NOT fomo — the greediness is a secondary trait.
    """
    greedy_ratio = features.get("greedy_ratio", 0)
    fomo_ratio = features.get("fomo_entry_ratio", 0)
    calm = features.get("calm_ratio", 0) + features.get("neutral_ratio", 0)

    # Is greedy the DOMINANT emotional state?
    greedy_dominant = greedy_ratio > calm

    score = 0.0
    if greedy_dominant:
        # Greedy IS dominant — score aggressively
        if greedy_ratio >= 0.6:
            score = 0.95
        elif greedy_ratio >= 0.45:
            score = 0.85
        elif greedy_ratio >= 0.35:
            score = 0.75
    else:
        # Greedy is NOT dominant — score conservatively
        if greedy_ratio >= 0.6:
            score = 0.70
        elif greedy_ratio >= 0.45:
            score = 0.55
        elif greedy_ratio >= 0.35:
            score = 0.40

    # Boost for FOMO rationale
    if fomo_ratio >= 0.5:
        score = min(score + 0.1, 1.0)
    elif fomo_ratio >= 0.3:
        score = min(score + 0.05, 1.0)

    evidence_trades = [t["tradeId"] for t in trades if t.get("emotionalState") == "greedy"]
    evidence_sessions = list(set(t["sessionId"] for t in trades if t.get("emotionalState") == "greedy"))

    return ("fomo_entries", score, evidence_sessions, evidence_trades)


def _detect_plan_non_adherence(features: dict, trades: list) -> tuple:
    """
    Plan non-adherence: consistently low planAdherence ratings.
    
    Calibrated: Casey Kim has plan_avg=2.09 (true positive).
    Sam Rivera has plan_avg=1.67 but is actually FOMO (greedy=0.83).
    Penalize when greedy is dominant to avoid masking FOMO.
    """
    plan_avg = features.get("plan_avg", 3)
    plan_low_ratio = features.get("plan_low_ratio", 0)
    greedy_ratio = features.get("greedy_ratio", 0)

    score = 0.0
    if plan_avg <= 1.8:
        score = 0.95
    elif plan_avg <= 2.2:
        score = 0.85
    elif plan_avg <= 2.5:
        score = 0.70
    elif plan_avg <= 2.8:
        score = 0.55

    if plan_low_ratio >= 0.6:
        score = min(score + 0.1, 1.0)

    # CRITICAL: If greedy is CLEARLY dominant (>0.6 AND greedy > calm),
    # the root cause is FOMO, not plan non-adherence.
    # Only penalize when greedy is overwhelmingly dominant.
    calm = features.get("calm_ratio", 0) + features.get("neutral_ratio", 0)
    greedy_dominant = greedy_ratio > calm
    if greedy_ratio >= 0.6 and greedy_dominant:
        score = max(score - 0.35, 0.0)
    elif greedy_ratio >= 0.55 and greedy_dominant:
        score = max(score - 0.2, 0.0)

    evidence_trades = [t["tradeId"] for t in trades if (t.get("planAdherence") or 3) <= 2]
    evidence_sessions = list(set(t["sessionId"] for t in trades if (t.get("planAdherence") or 3) <= 2))

    return ("plan_non_adherence", score, evidence_sessions, evidence_trades)


def _detect_premature_exit(features: dict, trades: list) -> tuple:
    """
    Premature exit: cutting winners too short.
    
    Calibrated: Morgan Bell has win_rate=1.0 (all wins!), fearful=0.74,
    avg_win_pnl_ratio=0.027. The signal is: all trades are wins but
    PnL is very small because Morgan exits too early out of fear.
    
    Key insight: 100% win rate + high fearful ratio = premature exit.
    """
    avg_win_ratio = features.get("avg_win_pnl_ratio", 0)
    avg_win_dur = features.get("avg_win_duration", 99999)
    dur_ratio = features.get("loss_win_duration_ratio", 1.0)
    win_rate = features.get("win_rate", 0)
    fearful_ratio = features.get("fearful_ratio", 0)

    score = 0.0

    # Classic premature exit: small win PnL relative to position
    if avg_win_ratio < 0.005 and avg_win_ratio > 0:
        score = 0.90
    elif avg_win_ratio < 0.015:
        score = 0.75
    elif avg_win_ratio < 0.03:
        score = 0.60
    elif avg_win_ratio < 0.05:
        score = 0.40

    # KEY SIGNAL: Very high win rate + fearful state = exiting too early
    # Morgan Bell pattern: 100% WR, fearful=0.74
    if win_rate >= 0.90 and fearful_ratio >= 0.5:
        score = max(score, 0.92)
    elif win_rate >= 0.85 and fearful_ratio >= 0.4:
        score = max(score, 0.80)
    elif win_rate >= 0.80 and fearful_ratio >= 0.3:
        score = max(score, 0.70)

    # Boost if losses are held much longer than wins (NOT premature exit pattern)
    # Actually for premature exit, losses should NOT be longer — the issue is about wins
    # But if dur_ratio is very low (wins are SHORT), that confirms premature exit
    if dur_ratio < 0.5 and dur_ratio > 0:
        score = min(score + 0.05, 1.0)

    wins = [t for t in trades if t.get("outcome") == "win"]
    evidence_trades = [t["tradeId"] for t in wins[:10]]
    evidence_sessions = list(set(t["sessionId"] for t in wins))

    return ("premature_exit", score, evidence_sessions, evidence_trades)


def _detect_loss_running(features: dict, trades: list) -> tuple:
    """
    Loss running: holding losing trades too long.
    """
    avg_loss_ratio = features.get("avg_loss_pnl_ratio", 0)
    dur_ratio = features.get("loss_win_duration_ratio", 1.0)
    avg_loss_dur = features.get("avg_loss_duration", 0)

    score = 0.0
    if avg_loss_ratio > 0.03 and dur_ratio > 2.0:
        score = 0.90
    elif avg_loss_ratio > 0.02 and dur_ratio > 1.5:
        score = 0.80
    elif avg_loss_ratio > 0.015:
        score = 0.65

    if avg_loss_dur > 7200:
        score = min(score + 0.1, 1.0)

    losses = [t for t in trades if t.get("outcome") == "loss"]
    evidence_trades = [t["tradeId"] for t in losses[:10]]
    evidence_sessions = list(set(t["sessionId"] for t in losses))

    return ("loss_running", score, evidence_sessions, evidence_trades)


def _detect_session_tilt(features: dict, trades: list) -> tuple:
    """
    Session tilt: progressive performance decline within sessions.
    """
    tilt_score = features.get("avg_tilt_score", 0)
    loss_follow = features.get("loss_follow_ratio", 0)

    score = 0.0
    if tilt_score > 0.4:
        score = 0.90
    elif tilt_score > 0.3:
        score = 0.80
    elif tilt_score > 0.2:
        score = 0.65

    if loss_follow > 0.5:
        score = min(score + 0.1, 1.0)
    elif loss_follow > 0.35:
        score = min(score + 0.05, 1.0)

    session_ids = list(set(t.get("sessionId") for t in trades))
    evidence_trades = [t["tradeId"] for t in trades if t.get("outcome") == "loss"]

    return ("session_tilt", score, session_ids, evidence_trades[:10])


def _detect_time_of_day_bias(features: dict, trades: list) -> tuple:
    """
    Time-of-day bias: significant performance difference between time periods.
    """
    time_spread = features.get("time_bias_spread", 0)
    am_pm_diff = features.get("am_pm_diff", 0)

    score = 0.0
    if am_pm_diff >= 0.5:
        score = 0.90
    elif am_pm_diff >= 0.35:
        score = 0.80
    elif am_pm_diff >= 0.25:
        score = 0.65

    if time_spread >= 0.6:
        score = min(score + 0.1, 1.0)

    evidence_sessions = list(set(t.get("sessionId") for t in trades))
    evidence_trades = [t["tradeId"] for t in trades[:10]]

    return ("time_of_day_bias", score, evidence_sessions, evidence_trades)


def _detect_position_sizing_inconsistency(features: dict, trades: list) -> tuple:
    """
    Position sizing inconsistency: wild variation in position sizes.
    
    Calibrated: Need to be more selective. Many traders have variable
    sizes due to different assets. The key is whether it's the DOMINANT
    behavioral issue vs a side effect.
    
    Quinn Torres has qty_cv=1.07, pos_value_cv=1.07 (moderate).
    Avery Chen has qty_cv=2.95, pos_value_cv=4.33 but is healthy.
    
    Solution: Raise thresholds and cross-check with emotional health.
    Healthy traders (calm, good plan adherence) get penalized.
    """
    qty_cv = features.get("qty_cv", 0)
    pos_cv = features.get("pos_value_cv", 0)
    calm = features.get("calm_ratio", 0) + features.get("neutral_ratio", 0)
    plan_avg = features.get("plan_avg", 3)

    score = 0.0
    if pos_cv >= 2.0:
        score = 0.90
    elif pos_cv >= 1.5:
        score = 0.80
    elif pos_cv >= 1.0:
        score = 0.70
    elif qty_cv >= 1.5:
        score = 0.65

    if qty_cv >= 2.0:
        score = min(score + 0.1, 1.0)

    # CRITICAL: Penalize if trader is otherwise healthy.
    # Healthy traders can have variable sizes without it being pathological.
    # If calm is dominant AND plan adherence is good, this is not a real pathology.
    if calm >= 0.7 and plan_avg >= 3.5:
        score = max(score - 0.5, 0.0)
    elif calm >= 0.5 and plan_avg >= 3.0:
        score = max(score - 0.25, 0.0)

    evidence_trades = [t["tradeId"] for t in trades]
    evidence_sessions = list(set(t.get("sessionId") for t in trades))

    return ("position_sizing_inconsistency", score, evidence_sessions, evidence_trades)


# ─── Helpers ────────────────────────────────────────────────────────────────


def _get_relevant_features(pathology: str, features: dict) -> dict:
    """Return the features most relevant to a pathology for reasoning output."""
    feature_map = {
        "revenge_trading": ["revenge_count", "revenge_ratio", "revenge_manual_count", "anxious_ratio", "fearful_ratio"],
        "overtrading": ["avg_trades_per_session", "max_trades_per_session", "max_trades_30min", "avg_gap_seconds"],
        "fomo_entries": ["greedy_ratio", "fomo_entry_ratio"],
        "plan_non_adherence": ["plan_avg", "plan_low_ratio", "plan_std"],
        "premature_exit": ["avg_win_pnl_ratio", "avg_win_duration", "win_rate", "fearful_ratio"],
        "loss_running": ["avg_loss_pnl_ratio", "avg_loss_duration", "loss_win_duration_ratio"],
        "session_tilt": ["avg_tilt_score", "loss_follow_ratio"],
        "time_of_day_bias": ["time_bias_spread", "am_pm_diff", "hour_win_rates"],
        "position_sizing_inconsistency": ["qty_cv", "pos_value_cv"],
    }
    keys = feature_map.get(pathology, [])
    return {k: features.get(k) for k in keys if k in features}
