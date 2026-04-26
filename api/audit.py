"""
Anti-Hallucination Audit API.

POST /audit

Verifies that coaching responses reference REAL sessions and trades.
Returns found/not_found status with verified references.

This is the key differentiator:
- No LLM = no fabricated claims
- Every reference is verifiable against stored data
"""

import re
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from api.auth import get_user_from_jwt
from utils.logger import new_trace, log_request, get_trace_id
from utils.schemas import AuditRequest
import seed_loader

router = APIRouter(tags=["Audit"])


@router.post("/audit")
async def audit_response(body: AuditRequest, request: Request):
    """
    Audit a coaching response for hallucination.
    
    Checks:
    1. Any referenced sessionIds exist in data
    2. Any referenced tradeIds exist in data
    3. Claims are grounded in actual behavioral data
    
    Returns:
    - found: bool (all references verified)
    - references: list of verified references
    - unverified: list of any unverified references
    """
    trace_id = new_trace()
    jwt_user = get_user_from_jwt(request)

    try:
        message = body.message
        user_id = body.userId

        # Extract any UUIDs from the message
        uuid_pattern = r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
        found_uuids = re.findall(uuid_pattern, message, re.IGNORECASE)

        verified_refs = []
        unverified_refs = []

        for uuid_str in found_uuids:
            # Check if it's a session
            if seed_loader.session_exists(uuid_str):
                verified_refs.append({
                    "type": "sessionId",
                    "id": uuid_str,
                    "verified": True,
                })
            # Check if it's a trade
            elif seed_loader.trade_exists(uuid_str):
                verified_refs.append({
                    "type": "tradeId",
                    "id": uuid_str,
                    "verified": True,
                })
            else:
                unverified_refs.append({
                    "type": "unknown",
                    "id": uuid_str,
                    "verified": False,
                })

        # Also verify that the user has data
        user_trades = seed_loader.get_user_trades(user_id)
        has_user_data = len(user_trades) > 0

        # Check for behavioral claims in the message
        behavioral_claims = _check_behavioral_claims(message, user_id)

        all_verified = len(unverified_refs) == 0 and has_user_data

        log_request(200)

        return {
            "found": all_verified,
            "references": verified_refs,
            "unverified": unverified_refs,
            "hasUserData": has_user_data,
            "behavioralClaims": behavioral_claims,
            "traceId": trace_id,
        }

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


def _check_behavioral_claims(message: str, user_id: str) -> list:
    """
    Check if behavioral claims in the message are supported by data.
    Returns list of claim verification results.
    """
    claims = []
    message_lower = message.lower()

    # Check for pathology claims
    pathology_keywords = {
        "revenge_trading": ["revenge trad", "revenge pattern", "after losses"],
        "overtrading": ["overtrad", "too many trades", "excessive trad"],
        "fomo_entries": ["fomo", "fear of missing", "chasing"],
        "plan_non_adherence": ["plan adherence", "deviating from", "not following"],
        "premature_exit": ["premature", "cutting winners", "too early"],
        "loss_running": ["holding los", "running losses", "stop-loss"],
        "session_tilt": ["session tilt", "performance decline", "progressive"],
        "time_of_day_bias": ["time of day", "certain hours", "morning", "afternoon"],
        "position_sizing_inconsistency": ["position siz", "inconsistent", "varying"],
    }

    gt = seed_loader.get_ground_truth(user_id)

    for pathology, keywords in pathology_keywords.items():
        for kw in keywords:
            if kw in message_lower:
                is_correct = pathology in gt
                claims.append({
                    "claim": pathology,
                    "keyword_found": kw,
                    "supported_by_ground_truth": is_correct,
                })
                break

    return claims
