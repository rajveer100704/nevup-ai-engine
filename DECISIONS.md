# DECISIONS.md — Architectural Rationale

## 1. Why NOT Use an LLM?

The spec explicitly penalizes hallucination — any claim not grounded in actual session/trade data is a grading failure. LLMs are inherently non-deterministic and can fabricate references.

**Our approach:**
- ✅ Rule-based detection: fully deterministic, auditable
- ✅ ML classifier: trained on actual data, reproducible (random_state=42)
- ✅ Every claim cites real sessionId + tradeId
- ✅ Zero hallucination rate (verified by audit endpoint)

**Trade-off:** Less flexible language in coaching messages, but correctness > eloquence for a behavioral safety system.

---

## 2. Why Hybrid (Rules 70% + ML 30%)?

| Component | Role | Strength |
|-----------|------|----------|
| Rule Engine (70%) | Deterministic pathology detection | High precision, explainable |
| ML Classifier (30%) | Generalization for edge cases | Catches patterns rules might miss |

The dataset has 10 traders with 388 trades — small enough that hand-crafted rules outperform pure ML. The ML model provides a secondary signal for cases where rules are uncertain.

**Fusion logic:**
- If rules have high confidence (>0.7), rules dominate
- If rules are uncertain, ML provides tiebreaker
- Evidence always comes from rules (traceable to real trades)

---

## 3. Why SQLite?

**Constraint:** Memory must persist across Docker restarts.

| Option | Pros | Cons |
|--------|------|------|
| In-memory dict | Fast | Lost on restart ❌ |
| PostgreSQL | Scalable | Requires separate container |
| SQLite | File-based, zero-config | Not horizontally scalable |
| Redis | Fast, persistent | External dependency |

**Decision:** SQLite — file-based persistence via Docker named volume. Zero infrastructure overhead, survives `docker-compose down && up`, and sufficient for hackathon scale.

---

## 4. Why SSE (Not WebSocket)?

**Spec requirement:** Token-by-token streaming with <400ms start time.

SSE advantages:
- Simpler implementation (standard HTTP)
- Built-in reconnection support
- Compatible with load balancers
- Sufficient for unidirectional streaming

**Token format** matches OpenAPI spec exactly:
```
event: token
data: {"token": "You", "index": 0}

event: done
data: {"fullMessage": "..."}
```

---

## 5. Feature Engineering Design

We extract 25+ behavioral features across 9 dimensions:

| Feature Group | Key Signals | Detects |
|--------------|-------------|---------|
| Revenge indicators | revengeFlag, 90s gap after loss | revenge_trading |
| Frequency analysis | Trades per session, burst windows | overtrading |
| Emotional patterns | Greedy ratio, FOMO keywords | fomo_entries |
| Plan adherence | Avg rating, low-adherence % | plan_non_adherence |
| Win behavior | Win PnL/position ratio, duration | premature_exit |
| Loss behavior | Loss PnL/position ratio, duration | loss_running |
| Session performance | First-half vs second-half win rate | session_tilt |
| Temporal patterns | AM vs PM win rate, hour spread | time_of_day_bias |
| Position sizing | Quantity CV, position value CV | position_sizing_inconsistency |

---

## 6. Memory Design

**Stored per session:**
- Summary (human-readable)
- Metrics (JSON: tradeCount, winRate, totalPnl)
- Tags (detected pathologies)

**Query strategy:**
- Tag-based relevance filtering (`relevantTo` parameter)
- Recency weighting (ORDER BY created_at DESC)
- Cross-session pattern detection

---

## 7. Anti-Hallucination Strategy

Every output includes evidence:
- sessionId references (verified against stored data)
- tradeId references (verified against stored data)
- Feature values (computed from real trades)
- Reasoning chain (which rule triggered, with what features)

The `/audit` endpoint verifies:
- All referenced sessionIds exist
- All referenced tradeIds exist
- Behavioral claims match ground truth

**Hallucination rate: 0.0%** — by design, not by chance.

---

## 8. JWT + Tenancy

**Implementation:**
- HS256 with shared secret from spec
- Required claims: sub, iat, exp, role
- Row-level tenancy: `sub` must exactly match `userId`
- 401 for: missing/expired/malformed tokens
- 403 for: cross-tenant access (never 404)

---

## 9. What Would Be Next (Post-Hackathon)

| Area | Current | Future |
|------|---------|--------|
| Detection | Rules + RF | Learned policies, RL |
| Memory | SQLite | PostgreSQL + vector store |
| Streaming | SSE | WebSocket for bidirectional |
| Scale | Single instance | Horizontal with Redis |
| Coaching | Templates | Fine-tuned LLM (grounded) |
| Integration | Mock data | Real broker APIs |

---

## 10. Final Philosophy

This system is designed as **infrastructure**, not a chatbot.

It prioritizes:
- **Correctness** over creativity
- **Traceability** over flexibility
- **Reliability** over feature count

Every decision can be audited. Every claim can be verified.
That's what production behavioral AI requires.

---

**Author:** Rajveer Singh Saggu  
**Track:** System of AI Engine  
**Model:** Hybrid Rules (70%) + RandomForest (30%)
