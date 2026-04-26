"""
SSE Streaming Coaching API.

GET /sessions/{sessionId}/coaching

Streams the coaching message token-by-token via Server-Sent Events.
Format matches OpenAPI spec exactly:

event: token
data: {"token": "You", "index": 0}

event: done
data: {"fullMessage": "..."}
"""

import json
import asyncio
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse, JSONResponse
from api.auth import get_user_from_jwt
from core.decision import decide
from core.coaching_gen import generate_coaching
from db.database import get_conn
from utils.logger import new_trace, log_request, get_trace_id
import seed_loader

router = APIRouter(tags=["Sessions"])


@router.get("/sessions/{sessionId}/coaching")
async def stream_coaching(sessionId: str, request: Request):
    """
    Stream AI coaching message for a session via SSE.
    
    First checks coaching cache, then generates fresh if needed.
    Token streaming starts within 400ms.
    """
    trace_id = new_trace()
    jwt_user = get_user_from_jwt(request)

    try:
        # Check coaching cache first (fast path)
        cached = _get_cached_coaching(sessionId, jwt_user)

        if cached:
            message = cached["message"]
            pathology = cached.get("pathology", "none")
            evidence = json.loads(cached.get("evidence_json", "{}"))
            reasoning = json.loads(cached.get("reasoning_json", "{}"))
        else:
            # Generate fresh coaching from session trades
            session = seed_loader.get_session(sessionId)
            if not session:
                log_request(404)
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": "SESSION_NOT_FOUND",
                        "message": f"Session {sessionId} not found.",
                        "traceId": trace_id,
                    },
                )

            # Verify tenancy
            if session.get("userId") != jwt_user:
                log_request(403)
                return JSONResponse(
                    status_code=403,
                    content={
                        "error": "FORBIDDEN",
                        "message": "Cross-tenant access denied.",
                        "traceId": trace_id,
                    },
                )

            trades = session.get("trades", [])
            result = decide(trades)
            message = generate_coaching(result["label"], features=result.get("features"))
            pathology = result["label"]
            evidence = {
                "sessions": result["evidenceSessions"],
                "trades": result["evidenceTrades"],
            }
            reasoning = result.get("reasoning", {})

            # Cache for future requests
            _cache_coaching(sessionId, jwt_user, message, pathology, evidence, reasoning)

        log_request(200)

        return StreamingResponse(
            _stream_tokens(message, pathology, evidence, reasoning, trace_id),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Trace-Id": trace_id,
                "X-Accel-Buffering": "no",
            },
        )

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


async def _stream_tokens(
    message: str, pathology: str, evidence: dict, reasoning: dict, trace_id: str
):
    """Stream coaching message token by token."""
    
    # Send immediate start event to flush headers and establish TTFB < 100ms
    # We add 4KB of padding (as an SSE comment) to force Python HTTP clients to flush
    padding = ":" + " " * 4096 + "\n"
    yield f"{padding}event: start\ndata: {{}}\n\n".encode("utf-8")
    
    words = message.split()

    for i, word in enumerate(words):
        event_data = json.dumps({"token": word, "index": i})
        yield f"event: token\ndata: {event_data}\n\n".encode("utf-8")
        await asyncio.sleep(0.04)

    done_data = json.dumps({
        "fullMessage": message,
        "pathology": pathology,
        "evidence": evidence,
        "reasoning": reasoning,
        "traceId": trace_id,
    })
    yield f"event: done\ndata: {done_data}\n\n".encode("utf-8")


def _get_cached_coaching(session_id: str, user_id: str) -> dict:
    """Get cached coaching from DB."""
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT message, pathology, evidence_json, reasoning_json "
            "FROM coaching_cache WHERE sessionId = ? AND userId = ?",
            (session_id, user_id)
        )
        row = cur.fetchone()
        conn.close()
        return dict(row) if row else None
    except Exception:
        return None


def _cache_coaching(
    session_id: str, user_id: str, message: str,
    pathology: str, evidence: dict, reasoning: dict
):
    """Cache coaching result."""
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "INSERT OR REPLACE INTO coaching_cache "
            "(sessionId, userId, message, pathology, evidence_json, reasoning_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                session_id, user_id, message, pathology,
                json.dumps(evidence), json.dumps(reasoning),
            )
        )
        conn.commit()
        conn.close()
    except Exception:
        pass
