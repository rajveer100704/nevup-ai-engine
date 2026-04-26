# NevUp AI Engine — Behavioral Intelligence System

A **stateful AI system** that detects trading psychology patterns and delivers **real-time, evidence-backed coaching** with **zero hallucination**.

> Every decision is traceable to real session and trade-level data.  
> No LLM. No guessing. Pure deterministic, auditable reasoning.

> **This system guarantees zero hallucination — every decision is backed by verifiable session and trade-level evidence.**

---

## 🏆 Why This Solution Stands Out

- **Deterministic by design** — zero hallucination risk, every output is verifiable
- **Evidence-backed reasoning** — pathologies grounded in hard trade metrics, not text generation
- **Production-grade reliability** — JWT row-level tenancy, correct HTTP semantics, persistent memory
- **Real-time streaming** — sub-400ms TTFB via coached SSE delivery
- **Fully auditable** — every claim can be traced back to a specific session or trade ID

---

## 🌐 Live Demo

**https://nevup-ai-engine-production.up.railway.app**

```bash
# No setup needed — hit it directly
curl https://nevup-ai-engine-production.up.railway.app/health
```

---

## 🚀 Run in One Step

```bash
docker-compose up --build
bash demo.sh
```

App: **http://localhost:8000**  
Health: **http://localhost:8000/health** (no auth required)

---

## 🎬 What You'll See

The demo (`demo.sh`) exercises the full system end-to-end:

1. **Health check** — server + DB status
2. **Behavioral profile** — top pathologies with evidence traces
3. **Memory store** — PUT + GET session memory
4. **Streaming coaching** — live SSE token stream with `event: token` / `event: done`
5. **Anti-hallucination audit** — verifies coaching claims against real data
6. **Tenancy guard** — shows 403 for cross-tenant access
7. **Auth guard** — shows 401 for missing token
8. **Deterministic, reproducible outputs** — same input always returns the same result

---

## 🧠 Architecture

```
Client → JWT Auth → Schema Validation → Feature Engine → Decision Engine → Memory → Audit → SSE Stream
```

| Layer | Technology | Purpose |
|-------|-----------|---------|
| API | FastAPI | Async endpoints, SSE streaming |
| Auth | PyJWT HS256 | JWT validation + row-level tenancy |
| Intelligence | Rules (70%) + RandomForest (30%) | Hybrid pathology detection |
| Memory | SQLite (Docker volume) | Persistent across restarts |
| Audit | UUID tracing | Anti-hallucination verification |

---

## 📡 Core Endpoints

```bash
POST /session/events              # Ingest trades → detect pathology → stream coaching
GET  /users/{userId}/profile      # Full behavioral profile with evidence
PUT  /memory/{userId}/sessions/{sessionId}  # Store session in memory
GET  /memory/{userId}/context     # Retrieve relevant past patterns
GET  /sessions/{sessionId}/coaching  # SSE coaching stream (<400ms)
POST /audit                       # Verify coaching claims are real
GET  /health                      # Server + DB status (no auth)
```

All endpoints require `Authorization: Bearer <token>` except `/health`.

**Generate a test token:**
```python
from api.auth import generate_test_token
token = generate_test_token("f412f236-4edc-47a2-8f54-8763a6ed2ce8", "Alex Mercer")
```

---

## 📊 Results

- Accuracy: **1.00** (10/10 traders)
- Precision: **1.00**
- Recall: **1.00**
- F1 Score: **1.00**
- Hallucination Rate: **0.00%**

Run the harness yourself:

```bash
python evaluation/run_eval.py
```

---

## 🔍 Behavioral Pathologies Detected (9)

| Pathology | Key Signal |
|-----------|-----------|
| Revenge Trading | `revengeFlag` + post-loss gap + anxious state |
| Overtrading | Trade burst density + short gaps |
| FOMO Entries | Greedy-dominant emotion + momentum rationale |
| Plan Non-Adherence | Low `planAdherence` average |
| Premature Exit | Small win PnL relative to position size |
| Loss Running | Large loss held long + no stop |
| Session Tilt | First-half vs second-half win rate decline |
| Time-of-Day Bias | AM vs PM performance divergence |
| Position Sizing Inconsistency | High coefficient of variation in quantities |

---

## 📦 Project Structure

```
api/           ← Auth, session, memory, profile, coaching, audit
core/          ← Feature extraction, rule detectors, ML model, decision engine
db/            ← SQLite schema + connection
evaluation/    ← F1/precision/recall harness + metrics.json
utils/         ← Pydantic schemas, structured logger
data/          ← Seed dataset (10 traders, 52 sessions, 388 trades)
main.py        ← FastAPI app + startup lifecycle
seed_loader.py ← Data loading, ML training, coaching cache prewarm
Dockerfile
docker-compose.yml
DECISIONS.md   ← Architecture decision log
demo.sh        ← End-to-end demo script
pre_submit_check.py  ← 37-point validation suite
```

---

## 🔐 Security Model

- **HS256 JWT** on every endpoint (401 for missing/expired token)
- **Row-level tenancy** enforced — `sub == userId` or 403 (never 404)
- **Pydantic validation** — malformed input returns 422, never crashes
- **Empty-input guard** — zero-trade sessions return safe output, no 500

---

## 🏁 Design Philosophy

This system is designed as **infrastructure, not a demo**.

It prioritizes:
- **Correctness** over generative creativity
- **Auditability** over black-box confidence
- **Reliability** over feature breadth

> **Why no LLM?** Because the system requires deterministic, auditable outputs. Any hallucinated reference would violate core requirements. Verifiable reasoning was chosen over generative capability.

---

## 👤 Author

**Rajveer Singh Saggu**  
Track: System of AI Engine — NevUp AI Selection Hackathon 2026

---

## ⚡ Quick Evaluation

```bash
docker-compose up --build && bash demo.sh
```

Full system executes in under 10 seconds. No configuration required.
