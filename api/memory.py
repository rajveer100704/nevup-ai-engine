"""
Memory Contract APIs.

STRICT spec compliance:
- PUT /memory/{userId}/sessions/{sessionId}
- GET /memory/{userId}/context?relevantTo=signal
- GET /memory/{userId}/sessions/{sessionId}

All endpoints enforce JWT auth + row-level tenancy.
Memory persists across Docker restarts (SQLite).
"""

from fastapi import APIRouter, Request, Query
from fastapi.responses import JSONResponse
from db.database import get_conn
from api.auth import get_user_from_jwt, enforce_tenancy
from utils.logger import new_trace, log_request, get_trace_id
from utils.schemas import MemoryPutRequest
import json

router = APIRouter(tags=["Memory"])


@router.put("/memory/{userId}/sessions/{sessionId}")
async def put_session(userId: str, sessionId: str, body: MemoryPutRequest, request: Request):
    """Store or update a session in memory."""
    trace_id = new_trace()
    jwt_user = get_user_from_jwt(request)
    enforce_tenancy(jwt_user, userId)

    try:
        conn = get_conn()
        cur = conn.cursor()

        cur.execute(
            "INSERT OR REPLACE INTO sessions (userId, sessionId, summary, metrics, tags) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                userId,
                sessionId,
                body.summary,
                json.dumps(body.metrics),
                json.dumps(body.tags),
            )
        )

        conn.commit()
        conn.close()

        log_request(200)
        return {"status": "stored", "sessionId": sessionId, "traceId": trace_id}

    except Exception as e:
        log_request(500, {"error": str(e)})
        return JSONResponse(
            status_code=500,
            content={"error": "INTERNAL_ERROR", "message": str(e), "traceId": trace_id},
        )


@router.get("/memory/{userId}/context")
async def get_context(userId: str, request: Request, relevantTo: str = Query(default="")):
    """
    Retrieve memory context for a user.
    
    Supports tag-based filtering and recency weighting.
    Returns past sessions and detected pattern IDs.
    """
    trace_id = new_trace()
    jwt_user = get_user_from_jwt(request)
    enforce_tenancy(jwt_user, userId)

    try:
        conn = get_conn()
        cur = conn.cursor()

        # Tag-based relevance + recency ordering
        if relevantTo:
            cur.execute("""
                SELECT userId, sessionId, summary, metrics, tags, created_at
                FROM sessions
                WHERE userId = ?
                ORDER BY
                    CASE WHEN tags LIKE ? THEN 0 ELSE 1 END,
                    created_at DESC
                LIMIT 10
            """, (userId, f"%{relevantTo}%"))
        else:
            cur.execute("""
                SELECT userId, sessionId, summary, metrics, tags, created_at
                FROM sessions
                WHERE userId = ?
                ORDER BY created_at DESC
                LIMIT 10
            """, (userId,))

        rows = cur.fetchall()
        conn.close()

        sessions = []
        pattern_ids = set()

        for row in rows:
            session_data = {
                "userId": row["userId"],
                "sessionId": row["sessionId"],
                "summary": row["summary"],
                "metrics": json.loads(row["metrics"]) if row["metrics"] else {},
                "tags": json.loads(row["tags"]) if row["tags"] else [],
                "created_at": row["created_at"],
            }
            sessions.append(session_data)

            # Collect pattern IDs from tags
            for tag in session_data["tags"]:
                pattern_ids.add(tag)

        log_request(200)
        return {
            "sessions": sessions,
            "patternIds": list(pattern_ids),
            "traceId": trace_id,
        }

    except Exception as e:
        log_request(500, {"error": str(e)})
        return JSONResponse(
            status_code=500,
            content={"error": "INTERNAL_ERROR", "message": str(e), "traceId": trace_id},
        )


@router.get("/memory/{userId}/sessions/{sessionId}")
async def get_session(userId: str, sessionId: str, request: Request):
    """Retrieve a specific session from memory."""
    trace_id = new_trace()
    jwt_user = get_user_from_jwt(request)
    enforce_tenancy(jwt_user, userId)

    try:
        conn = get_conn()
        cur = conn.cursor()

        cur.execute(
            "SELECT userId, sessionId, summary, metrics, tags, created_at "
            "FROM sessions WHERE userId = ? AND sessionId = ?",
            (userId, sessionId)
        )
        row = cur.fetchone()
        conn.close()

        if not row:
            log_request(404)
            return JSONResponse(
                status_code=404,
                content={
                    "error": "SESSION_NOT_FOUND",
                    "message": f"Session {sessionId} not found.",
                    "traceId": trace_id,
                },
            )

        session_data = {
            "userId": row["userId"],
            "sessionId": row["sessionId"],
            "summary": row["summary"],
            "metrics": json.loads(row["metrics"]) if row["metrics"] else {},
            "tags": json.loads(row["tags"]) if row["tags"] else [],
            "created_at": row["created_at"],
        }

        log_request(200)
        return {"session": session_data, "traceId": trace_id}

    except Exception as e:
        log_request(500, {"error": str(e)})
        return JSONResponse(
            status_code=500,
            content={"error": "INTERNAL_ERROR", "message": str(e), "traceId": trace_id},
        )
