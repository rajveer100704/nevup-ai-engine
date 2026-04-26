"""
JWT Authentication + Row-Level Tenancy Enforcement.

Secret: from jwt_format.md (shared across all tracks)
Algorithm: HS256
Tenancy: sub must exactly match userId — 403 on mismatch (never 404)
"""

import os
import jwt
from datetime import datetime, timezone
from fastapi import Request, HTTPException
from utils.logger import new_trace, set_user, get_trace_id, log_error

# Read from env var — falls back to the shared hackathon secret
SIGNING_SECRET = os.environ.get(
    "JWT_SECRET",
    "97791d4db2aa5f689c3cc39356ce35762f0a73aa70923039d8ef72a2840a1b02",
)
ALGORITHM = "HS256"



def get_user_from_jwt(request: Request) -> str:
    """
    Extract and validate JWT from Authorization header.
    Returns the userId (sub claim).
    
    Raises:
        HTTPException 401: Missing/malformed/expired token
    """
    trace_id = get_trace_id() or new_trace()
    
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        log_error(401, "UNAUTHORIZED", "Missing Authorization header")
        raise HTTPException(
            status_code=401,
            detail={
                "error": "UNAUTHORIZED",
                "message": "Missing Authorization header.",
                "traceId": trace_id,
            },
        )

    parts = auth_header.split(" ")
    if len(parts) != 2 or parts[0] != "Bearer":
        log_error(401, "UNAUTHORIZED", "Malformed Authorization header")
        raise HTTPException(
            status_code=401,
            detail={
                "error": "UNAUTHORIZED",
                "message": "Malformed Authorization header. Expected: Bearer <token>",
                "traceId": trace_id,
            },
        )

    token = parts[1]

    try:
        payload = jwt.decode(
            token,
            SIGNING_SECRET,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "iat", "exp", "role"]},
        )
    except jwt.ExpiredSignatureError:
        log_error(401, "TOKEN_EXPIRED", "JWT has expired")
        raise HTTPException(
            status_code=401,
            detail={
                "error": "TOKEN_EXPIRED",
                "message": "JWT has expired.",
                "traceId": trace_id,
            },
        )
    except jwt.InvalidTokenError as e:
        log_error(401, "INVALID_TOKEN", str(e))
        raise HTTPException(
            status_code=401,
            detail={
                "error": "INVALID_TOKEN",
                "message": f"Invalid JWT: {e}",
                "traceId": trace_id,
            },
        )

    user_id = payload["sub"]
    set_user(user_id)
    return user_id


def enforce_tenancy(jwt_user_id: str, path_user_id: str):
    """
    Enforce row-level tenancy.
    sub must EXACTLY match userId in path — return 403 on mismatch.
    NEVER return 404 for cross-tenant access.
    """
    if jwt_user_id != path_user_id:
        trace_id = get_trace_id()
        log_error(403, "FORBIDDEN", "Cross-tenant access denied")
        raise HTTPException(
            status_code=403,
            detail={
                "error": "FORBIDDEN",
                "message": "Cross-tenant access denied.",
                "traceId": trace_id,
            },
        )


def generate_test_token(user_id: str, name: str = "Test User") -> str:
    """Generate a test JWT for development/evaluation."""
    import time
    now = int(time.time())
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + 86400,  # 24 hours
        "role": "trader",
        "name": name,
    }
    return jwt.encode(payload, SIGNING_SECRET, algorithm=ALGORITHM)
