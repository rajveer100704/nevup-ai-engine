"""
Feature Extraction Engine.

Converts raw trade data → behavioral signals for each trader.
15+ features covering all 9 pathology dimensions.

Input: list of trade dicts (from seed dataset or API)
Output: feature dict used by rules + ML model
"""

from datetime import datetime
from collections import Counter, defaultdict
import numpy as np


def _parse_time(ts: str) -> datetime:
    """Parse ISO-8601 timestamp string."""
    if ts is None:
        return None
    # Handle both "2025-01-06T09:30:00.000Z" and "2025-01-06T09:30:00Z"
    ts = ts.replace("Z", "+00:00")
    return datetime.fromisoformat(ts)


def _seconds_between(t1_str: str, t2_str: str) -> float:
    """Seconds between two ISO timestamps."""
    t1 = _parse_time(t1_str)
    t2 = _parse_time(t2_str)
    if t1 is None or t2 is None:
        return 99999
    return abs((t2 - t1).total_seconds())


def extract_features(trades: list) -> dict:
    """
    Extract comprehensive behavioral features from a list of trades.
    
    Returns dict of features used by rule engine and ML model.
    """
    n = len(trades)
    if n == 0:
        return _empty_features()

    # ─── Basic Stats ────────────────────────────────────────────────────
    pnl_values = [t.get("pnl", 0) or 0 for t in trades]
    plan_values = [t.get("planAdherence", 3) or 3 for t in trades]
    quantities = [t.get("quantity", 1) or 1 for t in trades]
    emotions = [t.get("emotionalState", "neutral") or "neutral" for t in trades]
    outcomes = [t.get("outcome", "loss") or "loss" for t in trades]
    revenge_flags = [t.get("revengeFlag", False) for t in trades]

    wins = [t for t in trades if t.get("outcome") == "win"]
    losses = [t for t in trades if t.get("outcome") == "loss"]

    # ─── 1. Revenge Trading Features ────────────────────────────────────
    revenge_count = sum(1 for r in revenge_flags if r)
    revenge_ratio = revenge_count / n if n > 0 else 0

    # Count trades within 90s of a losing close + anxious/fearful
    revenge_manual = 0
    for i in range(1, n):
        prev = trades[i - 1]
        curr = trades[i]
        if prev.get("outcome") == "loss":
            gap = _seconds_between(prev.get("exitAt", ""), curr.get("entryAt", ""))
            if gap <= 90 and curr.get("emotionalState") in ("anxious", "fearful"):
                revenge_manual += 1

    # ─── 2. Overtrading Features ────────────────────────────────────────
    # Group trades by session
    session_counts = Counter(t.get("sessionId") for t in trades)
    avg_trades_per_session = np.mean(list(session_counts.values())) if session_counts else 0
    max_trades_per_session = max(session_counts.values()) if session_counts else 0

    # Trades per 30-min window (burst detection)
    max_trades_30min = _max_trades_in_window(trades, window_minutes=30)

    # Average gap between consecutive trades (sorted by entryAt)
    sorted_trades = sorted(trades, key=lambda t: t.get("entryAt", ""))
    gaps = []
    for i in range(1, len(sorted_trades)):
        gap = _seconds_between(sorted_trades[i - 1].get("entryAt", ""),
                               sorted_trades[i].get("entryAt", ""))
        if gap < 86400:  # Same day
            gaps.append(gap)
    avg_gap_seconds = np.mean(gaps) if gaps else 99999
    min_gap_seconds = np.min(gaps) if gaps else 99999

    # ─── 3. FOMO Features ──────────────────────────────────────────────
    emotion_counts = Counter(emotions)
    total_emotions = sum(emotion_counts.values())
    greedy_ratio = emotion_counts.get("greedy", 0) / total_emotions if total_emotions > 0 else 0
    anxious_ratio = emotion_counts.get("anxious", 0) / total_emotions if total_emotions > 0 else 0
    fearful_ratio = emotion_counts.get("fearful", 0) / total_emotions if total_emotions > 0 else 0
    calm_ratio = emotion_counts.get("calm", 0) / total_emotions if total_emotions > 0 else 0
    neutral_ratio = emotion_counts.get("neutral", 0) / total_emotions if total_emotions > 0 else 0

    # FOMO entry patterns (entry rationale analysis)
    rationales = [t.get("entryRationale", "") or "" for t in trades]
    fomo_keywords = ["momentum", "fomo", "breakout", "chase", "scalp", "quick"]
    fomo_entry_count = sum(
        1 for r in rationales
        if any(kw in r.lower() for kw in fomo_keywords)
    )
    fomo_entry_ratio = fomo_entry_count / n if n > 0 else 0

    # ─── 4. Plan Non-Adherence Features ─────────────────────────────────
    plan_avg = np.mean(plan_values)
    plan_low_count = sum(1 for p in plan_values if p <= 2)
    plan_low_ratio = plan_low_count / n if n > 0 else 0
    plan_std = float(np.std(plan_values)) if n > 1 else 0

    # ─── 5. Premature Exit Features ─────────────────────────────────────
    win_pnl_ratios = []
    for t in wins:
        pos_value = abs(t.get("entryPrice", 1) * t.get("quantity", 1))
        if pos_value > 0:
            win_pnl_ratios.append(abs(t.get("pnl", 0) or 0) / pos_value)
    avg_win_pnl_ratio = np.mean(win_pnl_ratios) if win_pnl_ratios else 0

    # Win durations (short = premature)
    win_durations = []
    for t in wins:
        dur = _seconds_between(t.get("entryAt", ""), t.get("exitAt", ""))
        if dur < 86400:
            win_durations.append(dur)
    avg_win_duration = np.mean(win_durations) if win_durations else 99999

    # ─── 6. Loss Running Features ───────────────────────────────────────
    loss_pnl_ratios = []
    for t in losses:
        pos_value = abs(t.get("entryPrice", 1) * t.get("quantity", 1))
        if pos_value > 0:
            loss_pnl_ratios.append(abs(t.get("pnl", 0) or 0) / pos_value)
    avg_loss_pnl_ratio = np.mean(loss_pnl_ratios) if loss_pnl_ratios else 0

    # Loss durations (long = running losses)
    loss_durations = []
    for t in losses:
        dur = _seconds_between(t.get("entryAt", ""), t.get("exitAt", ""))
        if dur < 86400:
            loss_durations.append(dur)
    avg_loss_duration = np.mean(loss_durations) if loss_durations else 0

    # Ratio of loss duration to win duration
    dur_ratio = (avg_loss_duration / avg_win_duration) if avg_win_duration > 0 else 1.0

    # ─── 7. Session Tilt Features ───────────────────────────────────────
    tilt_scores = []
    for sid, count in session_counts.items():
        session_trades = sorted(
            [t for t in trades if t.get("sessionId") == sid],
            key=lambda t: t.get("entryAt", "")
        )
        if len(session_trades) >= 4:
            mid = len(session_trades) // 2
            first_half = session_trades[:mid]
            second_half = session_trades[mid:]
            wr_first = sum(1 for t in first_half if t.get("outcome") == "win") / len(first_half)
            wr_second = sum(1 for t in second_half if t.get("outcome") == "win") / len(second_half)
            tilt_scores.append(wr_first - wr_second)  # Positive = declining

    avg_tilt = np.mean(tilt_scores) if tilt_scores else 0

    # Loss-following trades ratio (trade after a loss that is also a loss)
    loss_follow_count = 0
    for i in range(1, len(sorted_trades)):
        if sorted_trades[i - 1].get("outcome") == "loss" and sorted_trades[i].get("outcome") == "loss":
            loss_follow_count += 1
    loss_follow_ratio = loss_follow_count / (n - 1) if n > 1 else 0

    # ─── 8. Time-of-Day Bias Features ──────────────────────────────────
    hour_perf = defaultdict(lambda: {"wins": 0, "losses": 0})
    for t in trades:
        entry_time = _parse_time(t.get("entryAt", ""))
        if entry_time:
            hour = entry_time.hour
            if t.get("outcome") == "win":
                hour_perf[hour]["wins"] += 1
            elif t.get("outcome") == "loss":
                hour_perf[hour]["losses"] += 1

    hour_win_rates = {}
    for h, perf in hour_perf.items():
        total = perf["wins"] + perf["losses"]
        if total >= 2:
            hour_win_rates[h] = perf["wins"] / total

    time_bias_spread = 0
    if len(hour_win_rates) >= 2:
        rates = list(hour_win_rates.values())
        time_bias_spread = max(rates) - min(rates)

    # AM vs PM win rate difference
    am_wins, am_total = 0, 0
    pm_wins, pm_total = 0, 0
    for t in trades:
        entry_time = _parse_time(t.get("entryAt", ""))
        if entry_time:
            if entry_time.hour < 12:
                am_total += 1
                if t.get("outcome") == "win":
                    am_wins += 1
            else:
                pm_total += 1
                if t.get("outcome") == "win":
                    pm_wins += 1
    am_wr = am_wins / am_total if am_total > 0 else 0.5
    pm_wr = pm_wins / pm_total if pm_total > 0 else 0.5
    am_pm_diff = abs(am_wr - pm_wr)

    # ─── 9. Position Sizing Inconsistency Features ─────────────────────
    qty_array = np.array(quantities)
    qty_cv = float(np.std(qty_array) / np.mean(qty_array)) if np.mean(qty_array) > 0 else 0

    # Position value variation
    pos_values = [abs(t.get("entryPrice", 0) * t.get("quantity", 0)) for t in trades]
    pos_cv = float(np.std(pos_values) / np.mean(pos_values)) if np.mean(pos_values) > 0 else 0

    # ─── Overall Stats ──────────────────────────────────────────────────
    win_rate = len(wins) / n if n > 0 else 0
    total_pnl = sum(pnl_values)
    avg_pnl = np.mean(pnl_values)
    pnl_std = float(np.std(pnl_values)) if n > 1 else 0

    return {
        # Basic
        "n_trades": n,
        "n_sessions": len(session_counts),
        "win_rate": round(win_rate, 4),
        "total_pnl": round(total_pnl, 2),
        "avg_pnl": round(avg_pnl, 2),
        "pnl_std": round(pnl_std, 2),

        # 1. Revenge trading
        "revenge_count": revenge_count,
        "revenge_ratio": round(revenge_ratio, 4),
        "revenge_manual_count": revenge_manual,

        # 2. Overtrading
        "avg_trades_per_session": round(avg_trades_per_session, 2),
        "max_trades_per_session": max_trades_per_session,
        "max_trades_30min": max_trades_30min,
        "avg_gap_seconds": round(avg_gap_seconds, 2),

        # 3. FOMO
        "greedy_ratio": round(greedy_ratio, 4),
        "fomo_entry_ratio": round(fomo_entry_ratio, 4),

        # 4. Plan non-adherence
        "plan_avg": round(plan_avg, 2),
        "plan_low_ratio": round(plan_low_ratio, 4),
        "plan_std": round(plan_std, 2),

        # 5. Premature exit
        "avg_win_pnl_ratio": round(avg_win_pnl_ratio, 6),
        "avg_win_duration": round(avg_win_duration, 2),

        # 6. Loss running
        "avg_loss_pnl_ratio": round(avg_loss_pnl_ratio, 6),
        "avg_loss_duration": round(avg_loss_duration, 2),
        "loss_win_duration_ratio": round(dur_ratio, 4),

        # 7. Session tilt
        "avg_tilt_score": round(avg_tilt, 4),
        "loss_follow_ratio": round(loss_follow_ratio, 4),

        # 8. Time-of-day bias
        "time_bias_spread": round(time_bias_spread, 4),
        "am_pm_diff": round(am_pm_diff, 4),
        "hour_win_rates": {str(k): round(v, 4) for k, v in hour_win_rates.items()},

        # 9. Position sizing
        "qty_cv": round(qty_cv, 4),
        "pos_value_cv": round(pos_cv, 4),

        # Emotional distribution
        "calm_ratio": round(calm_ratio, 4),
        "anxious_ratio": round(anxious_ratio, 4),
        "fearful_ratio": round(fearful_ratio, 4),
        "greedy_ratio_full": round(greedy_ratio, 4),
        "neutral_ratio": round(neutral_ratio, 4),
    }


def _max_trades_in_window(trades: list, window_minutes: int = 30) -> int:
    """Find the maximum number of trades in any sliding window."""
    if not trades:
        return 0

    # Parse and sort entry times
    times = []
    for t in trades:
        parsed = _parse_time(t.get("entryAt", ""))
        if parsed:
            times.append(parsed)
    times.sort()

    if not times:
        return 0

    max_count = 1
    window_seconds = window_minutes * 60

    for i in range(len(times)):
        count = 1
        for j in range(i + 1, len(times)):
            if (times[j] - times[i]).total_seconds() <= window_seconds:
                count += 1
            else:
                break
        max_count = max(max_count, count)

    return max_count


def _empty_features() -> dict:
    """Return zero-valued features."""
    return {
        "n_trades": 0, "n_sessions": 0, "win_rate": 0, "total_pnl": 0,
        "avg_pnl": 0, "pnl_std": 0, "revenge_count": 0, "revenge_ratio": 0,
        "revenge_manual_count": 0, "avg_trades_per_session": 0,
        "max_trades_per_session": 0, "max_trades_30min": 0,
        "avg_gap_seconds": 99999, "greedy_ratio": 0, "fomo_entry_ratio": 0,
        "plan_avg": 3, "plan_low_ratio": 0, "plan_std": 0,
        "avg_win_pnl_ratio": 0, "avg_win_duration": 0,
        "avg_loss_pnl_ratio": 0, "avg_loss_duration": 0,
        "loss_win_duration_ratio": 1, "avg_tilt_score": 0,
        "loss_follow_ratio": 0, "time_bias_spread": 0, "am_pm_diff": 0,
        "hour_win_rates": {}, "qty_cv": 0, "pos_value_cv": 0,
        "calm_ratio": 0, "anxious_ratio": 0, "fearful_ratio": 0,
        "greedy_ratio_full": 0, "neutral_ratio": 0,
    }
