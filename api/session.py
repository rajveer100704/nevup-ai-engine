"""
Session Events Processing API.

POST /session/events
- Accepts a batch of trades for a session
- Runs behavioral analysis
- Stores results in memory
- Returns streaming SSE coaching response
"""

import json
import time
import asyncio
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse, JSONResponse
from api.auth import get_user_from_jwt, enforce_tenancy
from core.decision import decide
from core.coaching_gen import generate_coaching
from db.database import get_conn
from utils.logger import new_trace, log_request, get_trace_id
from utils.schemas import SessionEventsRequest

router = APIRouter(tags=["Sessions"])


@router.post("/session/events")
async def process_session_events(body: SessionEventsRequest, request: Request):
    """
    Process a batch of session trades and return streaming coaching.
    
    Pipeline:
    1. Validate JWT + tenancy
    2. Validate trade schema (Pydantic - auto 422)
    3. Guard: empty trades
    4. Run decision engine
    5. Store session in memory
    6. Cache coaching result
    7. Stream response via SSE
    """
    trace_id = new_trace()
    jwt_user = get_user_from_jwt(request)
    enforce_tenancy(jwt_user, body.userId)

    try:
        # Convert Pydantic models to dicts for the engine
        trades = [t.model_dump() for t in body.trades]

        # GUARD: Empty trades list
        if not trades:
            log_request(400, {"error": "EMPTY_TRADES"})
            return JSONResponse(
                status_code=400,
                content={
                    "error": "EMPTY_TRADES",
                    "message": "At least one trade is required for analysis.",
                    "traceId": trace_id,
                },
            )

        # Run decision engine
        result = decide(trades)

        # Generate coaching message
        coaching_msg = generate_coaching(
            result["label"],
            features=result.get("features"),
            evidence={
                "sessions": result["evidenceSessions"],
                "trades": result["evidenceTrades"],
            },
        )

        # Store session analysis in memory
        _store_session_analysis(
            body.userId, body.sessionId, result, coaching_msg
        )

        log_request(200, {"pathology": result["label"]})

        # Return streaming SSE response
        return StreamingResponse(
            _stream_coaching(coaching_msg, result, trace_id),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Trace-Id": trace_id,
                "X-Accel-Buffering": "no",  # Disable nginx buffering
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


async def _stream_coaching(message: str, result: dict, trace_id: str):
    """
    Stream coaching response as SSE events.
    
    Format matches OpenAPI spec exactly:
    event: token
    data: {"token": "word", "index": 0}
    
    event: done
    data: {"fullMessage": "...", "pathology": "...", "confidence": ...}
    """
    words = message.split()

    for i, word in enumerate(words):
        event_data = json.dumps({"token": word, "index": i})
        yield f"event: token\ndata: {event_data}\n\n"
        await asyncio.sleep(0.04)  # ~40ms between tokens

    # Final done event with full result
    done_data = json.dumps({
        "fullMessage": message,
        "pathology": result["label"],
        "confidence": result["confidence"],
        "evidenceSessions": result["evidenceSessions"][:5],
        "evidenceTrades": result["evidenceTrades"][:10],
        "reasoning": result.get("reasoning", {}),
        "traceId": trace_id,
    })
    yield f"event: done\ndata: {done_data}\n\n"


def _store_session_analysis(user_id: str, session_id: str, result: dict, coaching_msg: str):
    """Store session analysis results in memory for future context."""
    try:
        conn = get_conn()
        cur = conn.cursor()

        # Store session summary
        summary = (
            f"Detected {result['label']} (confidence: {result['confidence']:.0%}). "
            f"Analyzed {result['features'].get('n_trades', 0)} trades."
        )
        metrics = json.dumps({
            "pathology": result["label"],
            "confidence": result["confidence"],
            "n_trades": result["features"].get("n_trades", 0),
            "win_rate": result["features"].get("win_rate", 0),
        })
        tags = json.dumps([result["label"]] if result["label"] != "none" else [])

        cur.execute(
            "INSERT OR REPLACE INTO sessions (userId, sessionId, summary, metrics, tags) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, session_id, summary, metrics, tags)
        )

        # Cache coaching result
        cur.execute(
            "INSERT OR REPLACE INTO coaching_cache "
            "(sessionId, userId, message, pathology, evidence_json, reasoning_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                session_id, user_id, coaching_msg, result["label"],
                json.dumps({
                    "sessions": result["evidenceSessions"],
                    "trades": result["evidenceTrades"],
                }),
                json.dumps(result.get("reasoning", {})),
            )
        )

        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Warning: Failed to store session analysis: {e}")
