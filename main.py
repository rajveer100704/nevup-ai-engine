"""
NevUp AI Engine — Main Application.

A stateful behavioral intelligence engine that detects trading
pathologies, provides evidence-based coaching, and persists
memory across sessions.

Track 2: System of AI Engine
"""

import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from db.database import init_db
from utils.logger import new_trace, log_request, get_trace_id, set_user
import seed_loader

# Import routers
from api.memory import router as memory_router
from api.session import router as session_router
from api.profile import router as profile_router
from api.coaching import router as coaching_router
from api.audit import router as audit_router
from api.health import router as health_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init DB, load seed data, train ML model."""
    print("=" * 60)
    print("  NevUp AI Engine - Starting Up")
    print("=" * 60)

    # 1. Initialize database
    init_db()
    print("[OK] Database initialized")

    # 2. Load seed dataset
    seed_loader.load_seed_data()
    print("[OK] Seed data loaded")

    # 3. Populate memory store
    seed_loader.populate_memory()
    print("[OK] Memory populated")

    # 4. Train ML model
    seed_loader.train_ml_model()
    print("[OK] ML model trained")

    # 5. Pre-warm coaching cache (ensures <400ms streaming latency)
    seed_loader.prewarm_coaching_cache()
    print("[OK] Coaching cache pre-warmed")

    print("=" * 60)
    print("  NevUp AI Engine - Ready")
    _port = __import__("os").environ.get("PORT", "8000")
    print(f"  http://0.0.0.0:{_port}/health")
    print("=" * 60)

    yield

    print("NevUp AI Engine - Shutting down")


# ─── App Configuration ──────────────────────────────────────────────────────

app = FastAPI(
    title="NevUp AI Engine",
    description="Behavioral AI system for trading psychology coaching.",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Request Middleware (traceId + logging) ──────────────────────────────────

@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    """Add traceId to every request and log structured output."""
    trace_id = new_trace()
    start_time = time.time()

    try:
        response = await call_next(request)
        latency = round((time.time() - start_time) * 1000)
        log_request(response.status_code, {"latency_ms": latency})

        # Add traceId to response headers
        response.headers["X-Trace-Id"] = trace_id
        return response

    except Exception as e:
        latency = round((time.time() - start_time) * 1000)
        log_request(500, {"error": str(e), "latency_ms": latency})
        return JSONResponse(
            status_code=500,
            content={
                "error": "INTERNAL_ERROR",
                "message": "An unexpected error occurred.",
                "traceId": trace_id,
            },
        )


# ─── Global Exception Handler ───────────────────────────────────────────────

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch all unhandled exceptions — no HTTP 500 without traceId."""
    trace_id = get_trace_id() or "unknown"
    return JSONResponse(
        status_code=500,
        content={
            "error": "INTERNAL_ERROR",
            "message": str(exc),
            "traceId": trace_id,
        },
    )


# ─── Mount Routers ──────────────────────────────────────────────────────────

app.include_router(health_router)
app.include_router(memory_router)
app.include_router(session_router)
app.include_router(profile_router)
app.include_router(coaching_router)
app.include_router(audit_router)


# ─── Root ────────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "service": "NevUp AI Engine",
        "version": "1.0.0",
        "track": "System of AI Engine",
        "endpoints": {
            "health": "GET /health",
            "session_events": "POST /session/events",
            "memory_put": "PUT /memory/{userId}/sessions/{sessionId}",
            "memory_context": "GET /memory/{userId}/context",
            "memory_session": "GET /memory/{userId}/sessions/{sessionId}",
            "profile": "GET /users/{userId}/profile",
            "coaching": "GET /sessions/{sessionId}/coaching",
            "audit": "POST /audit",
        },
    }
