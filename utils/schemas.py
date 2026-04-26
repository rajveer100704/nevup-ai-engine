"""
Pydantic schemas matching the OpenAPI canonical trade contract exactly.
Any deviation breaks interoperability scoring.
"""

from pydantic import BaseModel, Field
from typing import Optional, List
from enum import Enum
from datetime import datetime


# ─── Enums (match OpenAPI exactly) ──────────────────────────────────────────

class Direction(str, Enum):
    long = "long"
    short = "short"


class TradeStatus(str, Enum):
    open = "open"
    closed = "closed"
    cancelled = "cancelled"


class AssetClass(str, Enum):
    equity = "equity"
    crypto = "crypto"
    forex = "forex"


class EmotionalState(str, Enum):
    calm = "calm"
    anxious = "anxious"
    greedy = "greedy"
    fearful = "fearful"
    neutral = "neutral"


class Outcome(str, Enum):
    win = "win"
    loss = "loss"


# ─── Trade Schema ───────────────────────────────────────────────────────────

class TradeInput(BaseModel):
    tradeId: str
    userId: str
    sessionId: str
    asset: str
    assetClass: AssetClass
    direction: Direction
    entryPrice: float
    exitPrice: Optional[float] = None
    quantity: float
    entryAt: str  # ISO-8601 string
    exitAt: Optional[str] = None
    status: TradeStatus
    outcome: Optional[Outcome] = None
    pnl: Optional[float] = None
    planAdherence: Optional[int] = Field(None, ge=1, le=5)
    emotionalState: Optional[EmotionalState] = None
    entryRationale: Optional[str] = None
    revengeFlag: Optional[bool] = False


# ─── Session Events Request ─────────────────────────────────────────────────

class SessionEventsRequest(BaseModel):
    userId: str
    sessionId: str
    trades: List[TradeInput]


# ─── Memory Request ─────────────────────────────────────────────────────────

class MemoryPutRequest(BaseModel):
    summary: str
    metrics: dict = {}
    tags: List[str] = []


# ─── Audit Request ──────────────────────────────────────────────────────────

class AuditRequest(BaseModel):
    message: str
    userId: str


# ─── Pathology Result ───────────────────────────────────────────────────────

class PathologyResult(BaseModel):
    pathology: str
    confidence: float
    evidenceSessions: List[str] = []
    evidenceTrades: List[str] = []


# ─── Behavioral Profile Response ────────────────────────────────────────────

class PeakPerformanceWindow(BaseModel):
    startHour: int
    endHour: int
    winRate: float


class BehavioralProfileResponse(BaseModel):
    userId: str
    generatedAt: str
    dominantPathologies: List[PathologyResult] = []
    strengths: List[str] = []
    peakPerformanceWindow: Optional[PeakPerformanceWindow] = None


# ─── Error Response ─────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    error: str
    message: str
    traceId: str


# ─── Health Response ────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str = "ok"
    dbConnection: str = "connected"
    queueLag: int = 0
    timestamp: str = ""
