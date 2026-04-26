"""
Health Check API.

GET /health (no auth required)

Returns system status matching OpenAPI HealthResponse schema.
"""

from datetime import datetime, timezone
from fastapi import APIRouter
from db.database import get_conn

router = APIRouter(tags=["System"])


@router.get("/health")
async def health_check():
    """
    Health check endpoint.
    
    Returns DB connection status and system info.
    No authentication required.
    """
    db_status = "connected"
    try:
        conn = get_conn()
        conn.execute("SELECT 1")
        conn.close()
    except Exception:
        db_status = "disconnected"

    status = "ok" if db_status == "connected" else "degraded"

    return {
        "status": status,
        "dbConnection": db_status,
        "queueLag": 0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
