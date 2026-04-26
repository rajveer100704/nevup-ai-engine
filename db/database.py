"""
SQLite persistent storage for memory system.
File-based DB survives Docker restarts (mounted volume).
"""

import sqlite3
import os

# Primary path: env var → /app/db (Docker with volume) → /tmp (Railway/Render)
_default_db = "/app/db/nevup.sqlite" if os.path.isdir("/app/db") else "/tmp/nevup.sqlite"
DB_PATH = os.environ.get("NEVUP_DB_PATH", _default_db)



def get_conn() -> sqlite3.Connection:
    """Get a SQLite connection. Creates parent dirs if needed."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize database tables."""
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            userId TEXT NOT NULL,
            sessionId TEXT NOT NULL,
            summary TEXT DEFAULT '',
            metrics TEXT DEFAULT '{}',
            tags TEXT DEFAULT '[]',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (userId, sessionId)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            tradeId TEXT PRIMARY KEY,
            userId TEXT NOT NULL,
            sessionId TEXT NOT NULL,
            asset TEXT,
            assetClass TEXT,
            direction TEXT,
            entryPrice REAL,
            exitPrice REAL,
            quantity REAL,
            entryAt TEXT,
            exitAt TEXT,
            status TEXT,
            outcome TEXT,
            pnl REAL,
            planAdherence INTEGER,
            emotionalState TEXT,
            entryRationale TEXT,
            revengeFlag INTEGER DEFAULT 0
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS profiles (
            userId TEXT PRIMARY KEY,
            profile_json TEXT NOT NULL,
            generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS coaching_cache (
            sessionId TEXT PRIMARY KEY,
            userId TEXT NOT NULL,
            message TEXT NOT NULL,
            pathology TEXT,
            evidence_json TEXT DEFAULT '[]',
            reasoning_json TEXT DEFAULT '{}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


def reset_db():
    """Reset database (for testing)."""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM sessions")
    cur.execute("DELETE FROM trades")
    cur.execute("DELETE FROM profiles")
    cur.execute("DELETE FROM coaching_cache")
    conn.commit()
    conn.close()
