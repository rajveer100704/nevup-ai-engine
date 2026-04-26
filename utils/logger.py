"""
Structured JSON logging with traceId correlation.
Every request emits a log entry; traceId matches error response bodies.
"""

import uuid
import time
import json
import logging
from datetime import datetime, timezone
from contextvars import ContextVar

# Per-request context
_trace_id: ContextVar[str] = ContextVar("trace_id", default="")
_user_id: ContextVar[str] = ContextVar("user_id", default="anonymous")
_start_time: ContextVar[float] = ContextVar("start_time", default=0.0)

logger = logging.getLogger("nevup")
logger.setLevel(logging.INFO)

handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(message)s"))
logger.addHandler(handler)


def new_trace() -> str:
    """Generate a new traceId for the current request."""
    trace_id = str(uuid.uuid4())
    _trace_id.set(trace_id)
    _start_time.set(time.time())
    return trace_id


def set_user(user_id: str):
    """Set the userId for the current request context."""
    _user_id.set(user_id)


def get_trace_id() -> str:
    """Get the current request's traceId."""
    return _trace_id.get()


def get_user_id() -> str:
    """Get the current request's userId."""
    return _user_id.get()


def log_request(status_code: int, extra: dict = None):
    """
    Emit a structured JSON log entry for the current request.
    Format matches spec requirement exactly.
    """
    elapsed = time.time() - _start_time.get()
    entry = {
        "traceId": _trace_id.get(),
        "userId": _user_id.get(),
        "latency": round(elapsed * 1000),  # ms
        "statusCode": status_code,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if extra:
        entry.update(extra)
    logger.info(json.dumps(entry))


def log_error(status_code: int, error: str, message: str):
    """Log an error with traceId correlation."""
    log_request(status_code, {"error": error, "message": message})
