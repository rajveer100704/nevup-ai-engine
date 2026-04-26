"""
Seed Dataset Loader.

Loads the NevUp seed dataset, indexes it by userId/sessionId,
trains the ML model, and pre-populates the memory store.
"""

import json
import os
from db.database import get_conn
from core.features import extract_features
from core import model as ml_model


# In-memory index for fast lookups
_traders = {}          # userId → trader dict
_sessions = {}         # sessionId → session dict
_trades = {}           # tradeId → trade dict
_ground_truth = {}     # userId → [pathologies]
_all_trades_by_user = {}  # userId → [trades]
_dataset = None


def load_seed_data(data_path: str = None):
    """Load seed dataset and build all indexes."""
    global _traders, _sessions, _trades, _ground_truth, _all_trades_by_user, _dataset

    if data_path is None:
        # Try multiple paths
        candidates = [
            "data/nevup_seed_dataset.json",
            "/app/data/nevup_seed_dataset.json",
            os.path.join(os.path.dirname(__file__), "data", "nevup_seed_dataset.json"),
        ]
        for p in candidates:
            if os.path.exists(p):
                data_path = p
                break

    if data_path is None or not os.path.exists(data_path):
        print(f"WARNING: Seed dataset not found. Searched: {candidates}")
        return

    with open(data_path, "r") as f:
        _dataset = json.load(f)

    # Build ground truth index
    for gt in _dataset.get("groundTruthLabels", []):
        user_id = gt["userId"]
        _ground_truth[user_id] = gt.get("pathologies", [])

    # Build trader/session/trade indexes
    for trader in _dataset.get("traders", []):
        user_id = trader["userId"]
        _traders[user_id] = trader
        _all_trades_by_user[user_id] = []

        for session in trader.get("sessions", []):
            session_id = session["sessionId"]
            _sessions[session_id] = session

            for trade in session.get("trades", []):
                trade_id = trade["tradeId"]
                _trades[trade_id] = trade
                _all_trades_by_user[user_id].append(trade)

    print(f"Loaded seed data: {len(_traders)} traders, "
          f"{len(_sessions)} sessions, {len(_trades)} trades")


def train_ml_model():
    """Train the ML model on seed dataset features + ground truth labels."""
    if not _traders:
        print("WARNING: No traders loaded, skipping ML training")
        return

    feature_list = []
    labels = []

    for user_id, trader in _traders.items():
        trades = _all_trades_by_user.get(user_id, [])
        features = extract_features(trades)
        feature_list.append(features)

        # Get ground truth label
        pathologies = _ground_truth.get(user_id, [])
        label = pathologies[0] if pathologies else "none"
        labels.append(label)

    ml_model.train(feature_list, labels)
    print(f"ML model trained on {len(feature_list)} traders")


def populate_memory():
    """Pre-populate the memory store with seed session data."""
    conn = get_conn()
    cur = conn.cursor()

    for user_id, trader in _traders.items():
        for session in trader.get("sessions", []):
            session_id = session["sessionId"]

            # Compute session summary
            trades = session.get("trades", [])
            summary = (
                f"Session with {session['tradeCount']} trades, "
                f"win rate {session['winRate']:.0%}, "
                f"P&L: ${session['totalPnl']:.2f}"
            )

            # Compute metrics
            metrics = json.dumps({
                "tradeCount": session["tradeCount"],
                "winRate": session["winRate"],
                "totalPnl": session["totalPnl"],
                "date": session.get("date", ""),
            })

            # Tags from ground truth
            tags = json.dumps(_ground_truth.get(user_id, []))

            cur.execute(
                "INSERT OR REPLACE INTO sessions (userId, sessionId, summary, metrics, tags) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, session_id, summary, metrics, tags)
            )

            # Store individual trades
            for trade in trades:
                cur.execute(
                    "INSERT OR REPLACE INTO trades "
                    "(tradeId, userId, sessionId, asset, assetClass, direction, "
                    "entryPrice, exitPrice, quantity, entryAt, exitAt, status, "
                    "outcome, pnl, planAdherence, emotionalState, entryRationale, revengeFlag) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        trade["tradeId"], trade["userId"], trade["sessionId"],
                        trade.get("asset"), trade.get("assetClass"), trade.get("direction"),
                        trade.get("entryPrice"), trade.get("exitPrice"), trade.get("quantity"),
                        trade.get("entryAt"), trade.get("exitAt"), trade.get("status"),
                        trade.get("outcome"), trade.get("pnl"),
                        trade.get("planAdherence"), trade.get("emotionalState"),
                        trade.get("entryRationale"),
                        1 if trade.get("revengeFlag") else 0,
                    )
                )

    conn.commit()
    conn.close()
    print(f"Memory populated: {len(_sessions)} sessions, {len(_trades)} trades")


def prewarm_coaching_cache():
    """
    Pre-warm coaching cache for all seed sessions.
    This ensures streaming latency < 400ms on first request.
    """
    from core.decision import decide
    from core.coaching_gen import generate_coaching

    conn = get_conn()
    cur = conn.cursor()
    cached = 0

    for session_id, session in _sessions.items():
        trades = session.get("trades", [])
        if not trades:
            continue

        user_id = trades[0].get("userId", "")
        result = decide(trades)
        message = generate_coaching(result["label"], features=result.get("features"))

        cur.execute(
            "INSERT OR REPLACE INTO coaching_cache "
            "(sessionId, userId, message, pathology, evidence_json, reasoning_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                session_id, user_id, message, result["label"],
                json.dumps({
                    "sessions": result["evidenceSessions"],
                    "trades": result["evidenceTrades"],
                }),
                json.dumps(result.get("reasoning", {})),
            )
        )
        cached += 1

    conn.commit()
    conn.close()
    print(f"Coaching cache pre-warmed: {cached} sessions")


# ─── Lookup Functions ───────────────────────────────────────────────────────


def get_trader(user_id: str) -> dict:
    return _traders.get(user_id)


def get_session(session_id: str) -> dict:
    return _sessions.get(session_id)


def get_trade(trade_id: str) -> dict:
    return _trades.get(trade_id)


def get_user_trades(user_id: str) -> list:
    return _all_trades_by_user.get(user_id, [])


def get_ground_truth(user_id: str) -> list:
    return _ground_truth.get(user_id, [])


def get_all_user_ids() -> list:
    return list(_traders.keys())


def get_ground_truth_map() -> dict:
    return dict(_ground_truth)


def session_exists(session_id: str) -> bool:
    """Check if a session exists in seed data or DB."""
    if session_id in _sessions:
        return True
    # Also check DB
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM sessions WHERE sessionId = ?", (session_id,))
    result = cur.fetchone()
    conn.close()
    return result is not None


def trade_exists(trade_id: str) -> bool:
    """Check if a trade exists in seed data or DB."""
    if trade_id in _trades:
        return True
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM trades WHERE tradeId = ?", (trade_id,))
    result = cur.fetchone()
    conn.close()
    return result is not None
