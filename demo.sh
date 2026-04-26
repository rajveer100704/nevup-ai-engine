#!/bin/bash
# ============================================================
#   NevUp AI Engine - Demo Script
#   Run this after: docker-compose up --build
# ============================================================

set -e

BASE_URL="${BASE_URL:-http://localhost:8000}"
USER_ID="f412f236-4edc-47a2-8f54-8763a6ed2ce8"

echo "============================================================"
echo "  NevUp AI Engine - Demo"
echo "============================================================"
echo ""

# Generate JWT token
TOKEN=$(python -c "
import sys; sys.path.insert(0, '.')
from api.auth import generate_test_token
print(generate_test_token('${USER_ID}', 'Alex Mercer'))
")

echo "JWT Token generated for Alex Mercer"
echo ""

# ─── 1. Health Check ─────────────────────────────────────────
echo "--- 1. Health Check (no auth) ---"
curl -s "$BASE_URL/health" | python -m json.tool
echo ""

# ─── 2. Behavioral Profile ───────────────────────────────────
echo "--- 2. Behavioral Profile (Alex Mercer) ---"
curl -s -H "Authorization: Bearer $TOKEN" \
    "$BASE_URL/users/$USER_ID/profile" | python -m json.tool
echo ""

# ─── 3. Memory Context ───────────────────────────────────────
echo "--- 3. Memory Context (filtered by revenge_trading) ---"
curl -s -H "Authorization: Bearer $TOKEN" \
    "$BASE_URL/memory/$USER_ID/context?relevantTo=revenge_trading" | python -m json.tool
echo ""

# ─── 4. Specific Session ─────────────────────────────────────
echo "--- 4. Retrieve Specific Session ---"
SESSION_ID="4f39c2ea-8687-41f7-85a0-1fafd3e976df"
curl -s -H "Authorization: Bearer $TOKEN" \
    "$BASE_URL/memory/$USER_ID/sessions/$SESSION_ID" | python -m json.tool
echo ""

# ─── 5. PUT Memory ───────────────────────────────────────────
echo "--- 5. Store New Session in Memory ---"
curl -s -X PUT -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    "$BASE_URL/memory/$USER_ID/sessions/demo-session-001" \
    -d '{
        "summary": "Demo session: 5 trades, moderate risk",
        "metrics": {"tradeCount": 5, "winRate": 0.6, "totalPnl": 150.0},
        "tags": ["revenge_trading"]
    }' | python -m json.tool
echo ""

# ─── 6. Streaming Coaching ───────────────────────────────────
echo "--- 6. Streaming Coaching (SSE) ---"
echo "(First 10 lines of streaming output)"
curl -N -s -H "Authorization: Bearer $TOKEN" \
    "$BASE_URL/sessions/$SESSION_ID/coaching" | head -20
echo ""
echo ""

# ─── 7. Anti-Hallucination Audit ─────────────────────────────
echo "--- 7. Audit (verify coaching claims) ---"
curl -s -X POST -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    "$BASE_URL/audit" \
    -d "{
        \"message\": \"You show signs of revenge trading after losses\",
        \"userId\": \"$USER_ID\"
    }" | python -m json.tool
echo ""

# ─── 8. Tenancy Test ─────────────────────────────────────────
echo "--- 8. Cross-Tenant Access (expect 403) ---"
OTHER_TOKEN=$(python -c "
import sys; sys.path.insert(0, '.')
from api.auth import generate_test_token
print(generate_test_token('wrong-user', 'Attacker'))
")
STATUS=$(curl -s -o /dev/null -w "%{http_code}" \
    -H "Authorization: Bearer $OTHER_TOKEN" \
    "$BASE_URL/users/$USER_ID/profile")
echo "HTTP Status: $STATUS (expected: 403)"
echo ""

# ─── 9. No Auth Test ─────────────────────────────────────────
echo "--- 9. Missing Auth (expect 401) ---"
STATUS=$(curl -s -o /dev/null -w "%{http_code}" \
    "$BASE_URL/users/$USER_ID/profile")
echo "HTTP Status: $STATUS (expected: 401)"
echo ""

echo "============================================================"
echo "  Demo Complete"
echo "============================================================"
