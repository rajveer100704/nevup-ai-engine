"""
Behavioral Profile API.

GET /users/{userId}/profile

Returns the BehavioralProfile matching the OpenAPI schema exactly:
- dominantPathologies with confidence + evidence (sessionIds + tradeIds)
- strengths
- peakPerformanceWindow
"""

import json
from datetime import datetime, timezone
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from api.auth import get_user_from_jwt, enforce_tenancy
from core.decision import decide
from core.features import extract_features
from core.rules import detect_all
from db.database import get_conn
from utils.logger import new_trace, log_request
import seed_loader

router = APIRouter(tags=["Users"])


@router.get("/users/{userId}/profile")
async def get_user_profile(userId: str, request: Request):
    """
    Generate behavioral profile for a user.
    
    Returns dominantPathologies, strengths, peakPerformanceWindow
    matching the OpenAPI BehavioralProfile schema exactly.
    """
    trace_id = new_trace()
    jwt_user = get_user_from_jwt(request)
    enforce_tenancy(jwt_user, userId)

    try:
        # Get user's trades (from seed data or DB)
        trades = seed_loader.get_user_trades(userId)

        if not trades:
            # Try loading from DB
            conn = get_conn()
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM trades WHERE userId = ? ORDER BY entryAt",
                (userId,)
            )
            rows = cur.fetchall()
            conn.close()
            trades = [dict(row) for row in rows] if rows else []

        if not trades:
            log_request(404)
            return JSONResponse(
                status_code=404,
                content={
                    "error": "USER_NOT_FOUND",
                    "message": f"No trading data found for user {userId}.",
                    "traceId": trace_id,
                },
            )

        # Run full analysis
        features = extract_features(trades)
        all_detections = detect_all(features, trades)

        # Build dominant pathologies (top detections above threshold)
        dominant = []
        for pathology, confidence, ev_sessions, ev_trades in all_detections:
            if confidence >= 0.5:
                dominant.append({
                    "pathology": pathology,
                    "confidence": round(confidence, 4),
                    "evidenceSessions": ev_sessions[:5],
                    "evidenceTrades": ev_trades[:10],
                })

        # Detect strengths
        strengths = _detect_strengths(features, trades)

        # Find peak performance window
        peak_window = _find_peak_window(trades)

        profile = {
            "userId": userId,
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "dominantPathologies": dominant,
            "strengths": strengths,
            "peakPerformanceWindow": peak_window,
        }

        # Cache profile
        _cache_profile(userId, profile)

        log_request(200)
        return profile

    except Exception as e:
        log_request(500, {"error": str(e)})
        return JSONResponse(
            status_code=500,
            content={
                "error": "INTERNAL_ERROR",
                "message": str(e),
                "traceId": trace_id,
            },
        )


def _detect_strengths(features: dict, trades: list) -> list:
    """Detect positive behavioral patterns."""
    strengths = []

    win_rate = features.get("win_rate", 0)
    plan_avg = features.get("plan_avg", 0)
    calm_ratio = features.get("calm_ratio", 0)
    revenge_ratio = features.get("revenge_ratio", 0)

    if win_rate >= 0.6:
        strengths.append(f"Strong win rate ({win_rate:.0%})")
    if plan_avg >= 3.5:
        strengths.append(f"Good plan adherence (avg {plan_avg:.1f}/5)")
    if calm_ratio >= 0.5:
        strengths.append("Maintains emotional composure in most trades")
    if revenge_ratio < 0.05:
        strengths.append("Rarely engages in revenge trading")
    if features.get("qty_cv", 999) < 0.3:
        strengths.append("Consistent position sizing")

    if not strengths:
        strengths.append("Showing awareness by tracking trading behavior")

    return strengths


def _find_peak_window(trades: list) -> dict:
    """Find the hour range with highest win rate."""
    from collections import defaultdict
    from core.features import _parse_time

    hour_stats = defaultdict(lambda: {"wins": 0, "total": 0})

    for t in trades:
        entry = _parse_time(t.get("entryAt", ""))
        if entry:
            hour = entry.hour
            hour_stats[hour]["total"] += 1
            if t.get("outcome") == "win":
                hour_stats[hour]["wins"] += 1

    if not hour_stats:
        return None

    # Find best hour
    best_hour = None
    best_wr = 0
    for h, stats in hour_stats.items():
        if stats["total"] >= 3:
            wr = stats["wins"] / stats["total"]
            if wr > best_wr:
                best_wr = wr
                best_hour = h

    if best_hour is None:
        return None

    return {
        "startHour": best_hour,
        "endHour": min(best_hour + 2, 23),
        "winRate": round(best_wr, 4),
    }


def _cache_profile(user_id: str, profile: dict):
    """Cache generated profile in DB."""
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "INSERT OR REPLACE INTO profiles (userId, profile_json) VALUES (?, ?)",
            (user_id, json.dumps(profile))
        )
        conn.commit()
        conn.close()
    except Exception:
        pass
